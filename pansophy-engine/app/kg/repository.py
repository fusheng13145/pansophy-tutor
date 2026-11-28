"""图谱入库（T2.3 / KG-4、KG-5）：候选节点与关系经 Bolt 持久化到 Neo4j。

口径（T1.4 本体）：
- 图谱以课程为边界，节点唯一键为 ``(course_ref, name)``；
- 边统一 ``:RELATES``，受控类型存 ``type`` 属性，原始标签 ``raw_label`` 留痕；
- 候选先入库并带 ``CANDIDATE`` 状态，T2.4 校验后流转 ``APPROVED``；
- 增量 MERGE：存在则更新属性与溯源，不主动清理陈旧节点；
- 节点 / 关系均挂结构化溯源与 ``created_at / updated_at`` 留痕（KG-5）。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol, runtime_checkable

from pydantic import BaseModel

from app.config import settings
from app.kg.schema import (
    EntityType,
    KnowledgeGraph,
    KnowledgeNode,
    KnowledgeRelation,
    NodeStatus,
    Provenance,
    RelationType,
)

try:  # CI 轻量环境可能未装驱动，缺失时在装配期显式报错
    from neo4j import GraphDatabase
except ImportError:  # pragma: no cover - 依赖未安装的隔离分支
    GraphDatabase = None


class GraphStoreUnavailableError(RuntimeError):
    """图谱存储不可达、驱动缺失或写入失败；上层据此降级，不包装成成功。"""


class WriteSummary(BaseModel):
    """入库结果摘要：写入 / 更新的节点数与关系数。"""

    nodes_upserted: int
    relations_upserted: int


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _node_props(node: KnowledgeNode, course_ref: str | None) -> dict:
    prov = node.provenance
    # 关系端点占位节点往往没有 chapter，但同一批关系带有 prov_section；
    # 用来源小节兜底，避免后续层次树把大量知识点丢进“未归类”。
    chapter = node.chapter or (prov.section if prov else None)
    return {
        "name": node.name,
        "type": node.type.value,
        "definition": node.definition,
        "aliases": node.aliases,
        "chapter": chapter,
        "order_index": node.order_index,
        "status": node.status.value,
        "course_ref": course_ref or node.course_ref,
        "chapter_ref": node.chapter_ref,
        "prov_doc": prov.doc if prov else None,
        "prov_section": prov.section if prov else None,
        "prov_chunk_index": prov.chunk_index if prov else None,
        "prov_evidence": prov.evidence if prov else None,
    }


def _relation_props(rel: KnowledgeRelation, course_ref: str | None) -> dict:
    prov = rel.provenance
    return {
        "course_ref": course_ref,
        "source": rel.source,
        "target": rel.target,
        "type": rel.type.value,
        "raw_label": rel.raw_label,
        "confidence": rel.confidence,
        "prov_doc": prov.doc if prov else None,
        "prov_section": prov.section if prov else None,
        "prov_chunk_index": prov.chunk_index if prov else None,
        "prov_evidence": prov.evidence if prov else None,
    }


def _provenance_of(doc, section, chunk_index, evidence) -> Provenance | None:
    if not any([doc, section, chunk_index, evidence]):
        return None
    return Provenance(doc=doc, section=section, chunk_index=chunk_index, evidence=evidence)


def _row_to_node(rec: dict) -> KnowledgeNode:
    return KnowledgeNode(
        type=EntityType(rec["type"]),
        name=rec["name"],
        definition=rec.get("definition"),
        aliases=rec.get("aliases") or [],
        chapter=rec.get("chapter"),
        order_index=rec.get("order_index"),
        status=NodeStatus(rec["status"]),
        chapter_ref=rec.get("chapter_ref"),
        provenance=_provenance_of(
            rec.get("prov_doc"), rec.get("prov_section"),
            rec.get("prov_chunk_index"), rec.get("prov_evidence"),
        ),
    )


def _row_to_relation(rec: dict) -> KnowledgeRelation:
    return KnowledgeRelation(
        source=rec["source"],
        target=rec["target"],
        type=RelationType(rec["type"]),
        raw_label=rec.get("raw_label"),
        confidence=rec.get("confidence"),
        provenance=_provenance_of(
            rec.get("prov_doc"), rec.get("prov_section"),
            rec.get("prov_chunk_index"), rec.get("prov_evidence"),
        ),
    )


@runtime_checkable
class GraphRepository(Protocol):
    """图谱存储统一接口：候选图谱持久化、抽检查询与校验变更。"""

    def upsert_graph(self, graph: KnowledgeGraph) -> WriteSummary:
        """增量 MERGE 节点与关系，返回写入摘要。"""

    def list_nodes(self, course_ref: str, *, status: NodeStatus | None = None) -> list[KnowledgeNode]:
        """按课程列出节点，可按治理状态过滤。"""

    def list_relations(self, course_ref: str) -> list[KnowledgeRelation]:
        """按课程列出关系。"""

    def delete_by_document(self, course_ref: str, doc_name: str) -> int:
        """删除某文档作为溯源的节点与关系，返回删除节点数。"""

    def close(self) -> None:
        """释放驱动连接。"""


class Neo4jGraphRepository:
    """Neo4j 持久化实现；仅操作自有标签 ``:KnowledgeNode`` / ``:RELATES``。"""

    def __init__(
        self,
        uri: str,
        username: str,
        password: str,
        *,
        driver: object | None = None,
    ) -> None:
        if driver is None:
            if GraphDatabase is None:
                raise GraphStoreUnavailableError("neo4j 驱动未安装：pip install neo4j")
            auth = None if not password else (username, password)
            try:
                self._driver = GraphDatabase.driver(uri, auth=auth)
                self._driver.verify_connectivity()
            except Exception as exc:
                raise GraphStoreUnavailableError(f"图谱存储不可用：{exc}") from exc
            self._ensure_indexes()
        else:
            self._driver = driver

    def _ensure_indexes(self) -> None:
        with self._driver.session() as session:
            session.run(
                "CREATE INDEX kp_course_name IF NOT EXISTS "
                "FOR (n:KnowledgeNode) ON (n.course_ref, n.name)"
            )

    def close(self) -> None:
        self._driver.close()

    def upsert_graph(self, graph: KnowledgeGraph) -> WriteSummary:
        course_ref = graph.course_ref
        nodes: list[KnowledgeNode] = list(graph.nodes)
        known = {node.name for node in nodes}

        # 关系端点若未出现在概念集中，补建候选占位节点，避免边因端点缺失被丢弃。
        for rel in graph.relations:
            for endpoint in (rel.source, rel.target):
                if endpoint not in known:
                    nodes.append(
                        KnowledgeNode(
                            type=EntityType.CONCEPT,
                            name=endpoint,
                            status=NodeStatus.CANDIDATE,
                            course_ref=course_ref,
                            provenance=rel.provenance,
                        )
                    )
                    known.add(endpoint)

        now = _now()
        node_payload = [_node_props(node, course_ref) for node in nodes]
        relation_payload = [_relation_props(rel, course_ref) for rel in graph.relations]

        try:
            with self._driver.session() as session:
                with session.begin_transaction() as tx:
                    tx.run(
                        """
                        UNWIND $nodes AS n
                        MERGE (k:KnowledgeNode {course_ref: n.course_ref, name: n.name})
                        ON CREATE SET k.created_at = $now
                        SET k.type = n.type,
                            k.definition = n.definition,
                            k.aliases = n.aliases,
                            k.chapter = COALESCE(n.chapter, k.chapter),
                            k.order_index = n.order_index,
                            k.status = n.status,
                            k.chapter_ref = n.chapter_ref,
                            k.prov_doc = n.prov_doc,
                            k.prov_section = COALESCE(n.prov_section, k.prov_section),
                            k.prov_chunk_index = n.prov_chunk_index,
                            k.prov_evidence = n.prov_evidence,
                            k.updated_at = $now
                        """,
                        nodes=node_payload,
                        now=now,
                    )
                    tx.run(
                        """
                        UNWIND $rels AS r
                        MATCH (a:KnowledgeNode {course_ref: r.course_ref, name: r.source}),
                              (b:KnowledgeNode {course_ref: r.course_ref, name: r.target})
                        MERGE (a)-[e:RELATES {
                            course_ref: r.course_ref, source: r.source,
                            target: r.target, type: r.type
                        }]->(b)
                        ON CREATE SET e.created_at = $now
                        SET e.raw_label = r.raw_label,
                            e.confidence = r.confidence,
                            e.prov_doc = r.prov_doc,
                            e.prov_section = r.prov_section,
                            e.prov_chunk_index = r.prov_chunk_index,
                            e.prov_evidence = r.prov_evidence,
                            e.updated_at = $now
                        """,
                        rels=relation_payload,
                        now=now,
                    )
        except GraphStoreUnavailableError:
            raise
        except Exception as exc:
            raise GraphStoreUnavailableError(f"图谱写入失败：{exc}") from exc

        return WriteSummary(
            nodes_upserted=len(nodes),
            relations_upserted=len(graph.relations),
        )

    # ── 抽检查询 ──────────────────────────────────────────────────────────

    def list_nodes(self, course_ref: str, *, status: NodeStatus | None = None) -> list[KnowledgeNode]:
        try:
            with self._driver.session() as session:
                records = session.run(
                    """
                    MATCH (n:KnowledgeNode {course_ref: $c})
                    WHERE $status IS NULL OR n.status = $status
                    RETURN n.name AS name, n.type AS type, n.definition AS definition,
                           n.aliases AS aliases, n.chapter AS chapter, n.order_index AS order_index,
                           n.status AS status, n.chapter_ref AS chapter_ref,
                           n.prov_doc AS prov_doc, n.prov_section AS prov_section,
                           n.prov_chunk_index AS prov_chunk_index, n.prov_evidence AS prov_evidence
                    ORDER BY n.order_index, n.name
                    """,
                    c=course_ref,
                    status=status.value if status else None,
                )
                return [_row_to_node(record.data()) for record in records]
        except GraphStoreUnavailableError:
            raise
        except Exception as exc:
            raise GraphStoreUnavailableError(f"节点查询失败：{exc}") from exc

    def list_relations(self, course_ref: str) -> list[KnowledgeRelation]:
        try:
            with self._driver.session() as session:
                records = session.run(
                    """
                    MATCH (a:KnowledgeNode {course_ref: $c})-[r:RELATES]->(b:KnowledgeNode)
                    RETURN a.name AS source, b.name AS target, r.type AS type,
                           r.raw_label AS raw_label, r.confidence AS confidence,
                           r.prov_doc AS prov_doc, r.prov_section AS prov_section,
                           r.prov_chunk_index AS prov_chunk_index, r.prov_evidence AS prov_evidence
                    ORDER BY source, target
                    """,
                    c=course_ref,
                )
                return [_row_to_relation(record.data()) for record in records]
        except GraphStoreUnavailableError:
            raise
        except Exception as exc:
            raise GraphStoreUnavailableError(f"关系查询失败：{exc}") from exc

    def delete_by_document(self, course_ref: str, doc_name: str) -> int:
        """删除该文档作为溯源的节点；关系随节点 DETACH DELETE 一并清理。"""
        try:
            with self._driver.session() as session:
                record = session.run(
                    """
                    MATCH (n:KnowledgeNode {course_ref: $c})
                    WHERE n.prov_doc = $d
                    DETACH DELETE n
                    RETURN count(n) AS removed
                    """,
                    c=course_ref,
                    d=doc_name,
                ).single()
                return int(record["removed"]) if record else 0
        except GraphStoreUnavailableError:
            raise
        except Exception as exc:
            raise GraphStoreUnavailableError(f"文档图谱清理失败：{exc}") from exc

    # ── 校验变更（T2.4）───────────────────────────────────────────────────

    def set_node_status(
        self, course_ref: str, name: str, status: NodeStatus, *, updated_by: str | None = None
    ) -> bool:
        now = _now()
        try:
            with self._driver.session() as session:
                record = session.run(
                    """
                    MATCH (n:KnowledgeNode {course_ref: $c, name: $name})
                    SET n.status = $status, n.updated_at = $now, n.updated_by = $by
                    RETURN n.name AS name
                    """,
                    c=course_ref, name=name, status=status.value, now=now, by=updated_by,
                ).single()
            return record is not None
        except GraphStoreUnavailableError:
            raise
        except Exception as exc:
            raise GraphStoreUnavailableError(f"状态流转失败：{exc}") from exc

    def update_node(
        self,
        course_ref: str,
        name: str,
        *,
        definition: str | None = None,
        aliases: list[str] | None = None,
        chapter: str | None = None,
        updated_by: str | None = None,
    ) -> bool:
        sets = ["n.updated_at = $now", "n.updated_by = $by"]
        params: dict = {"c": course_ref, "name": name, "now": _now(), "by": updated_by}
        if definition is not None:
            sets.append("n.definition = $definition")
            params["definition"] = definition
        if aliases is not None:
            sets.append("n.aliases = $aliases")
            params["aliases"] = aliases
        if chapter is not None:
            sets.append("n.chapter = $chapter")
            params["chapter"] = chapter
        try:
            with self._driver.session() as session:
                record = session.run(
                    f"MATCH (n:KnowledgeNode {{course_ref: $c, name: $name}}) "
                    f"SET {', '.join(sets)} RETURN n.name AS name",
                    **params,
                ).single()
            return record is not None
        except GraphStoreUnavailableError:
            raise
        except Exception as exc:
            raise GraphStoreUnavailableError(f"节点修正失败：{exc}") from exc

    def rename_node(
        self, course_ref: str, name: str, new_name: str, *, updated_by: str | None = None
    ) -> bool:
        try:
            with self._driver.session() as session:
                record = session.run(
                    """
                    MATCH (n:KnowledgeNode {course_ref: $c, name: $name})
                    SET n.name = $new_name, n.updated_at = $now, n.updated_by = $by
                    RETURN n.name AS name
                    """,
                    c=course_ref, name=name, new_name=new_name, now=_now(), by=updated_by,
                ).single()
            return record is not None
        except GraphStoreUnavailableError:
            raise
        except Exception as exc:
            raise GraphStoreUnavailableError(f"节点改名失败：{exc}") from exc

    def delete_node(self, course_ref: str, name: str) -> bool:
        try:
            with self._driver.session() as session:
                hit = session.run(
                    "MATCH (n:KnowledgeNode {course_ref: $c, name: $name}) "
                    "RETURN n.name AS name",
                    c=course_ref, name=name,
                ).single()
                if hit is None:
                    return False
                session.run(
                    "MATCH (n:KnowledgeNode {course_ref: $c, name: $name}) "
                    "DETACH DELETE n",
                    c=course_ref, name=name,
                )
            return True
        except GraphStoreUnavailableError:
            raise
        except Exception as exc:
            raise GraphStoreUnavailableError(f"节点删除失败：{exc}") from exc

    def merge_nodes(
        self,
        course_ref: str,
        primary: str,
        duplicates: list[str],
        *,
        updated_by: str | None = None,
    ) -> WriteSummary:
        now = _now()
        try:
            with self._driver.session() as session:
                with session.begin_transaction() as tx:
                    primary_record = tx.run(
                        "MATCH (p:KnowledgeNode {course_ref: $c, name: $p}) "
                        "RETURN p.aliases AS aliases",
                        c=course_ref, p=primary,
                    ).single()
                    if primary_record is None:
                        raise GraphStoreUnavailableError(f"主节点不存在：{primary}")

                    merged_aliases: list[str] = list(primary_record["aliases"] or [])
                    removed = 0
                    for duplicate in duplicates:
                        if duplicate == primary:
                            continue
                        duplicate_record = tx.run(
                            "MATCH (d:KnowledgeNode {course_ref: $c, name: $d}) "
                            "RETURN d.aliases AS aliases",
                            c=course_ref, d=duplicate,
                        ).single()
                        if duplicate_record is None:
                            continue
                        for alias in (duplicate_record["aliases"] or []):
                            if alias and alias not in merged_aliases:
                                merged_aliases.append(alias)

                        edges = list(tx.run(
                            """
                            MATCH (dup:KnowledgeNode {course_ref: $c, name: $d})
                            OPTIONAL MATCH (dup)-[r:RELATES]->(other:KnowledgeNode)
                            RETURN 'out' AS dir, other.name AS other, r.type AS type,
                                   r.raw_label AS raw_label, r.confidence AS confidence
                            UNION
                            MATCH (other:KnowledgeNode)-[r:RELATES]->(dup:KnowledgeNode)
                            RETURN 'in' AS dir, other.name AS other, r.type AS type,
                                   r.raw_label AS raw_label, r.confidence AS confidence
                            """,
                            c=course_ref, d=duplicate,
                        ))
                        for edge in edges:
                            other = edge["other"]
                            if not other or other == primary:
                                continue
                            self._relink_edge(
                                tx, course_ref, primary, other, edge, now,
                                direction=edge["dir"],
                            )
                        tx.run(
                            "MATCH (d:KnowledgeNode {course_ref: $c, name: $d}) DETACH DELETE d",
                            c=course_ref, d=duplicate,
                        )
                        removed += 1

                    tx.run(
                        """
                        MATCH (p:KnowledgeNode {course_ref: $c, name: $p})
                        SET p.aliases = $aliases, p.updated_at = $now, p.updated_by = $by
                        """,
                        c=course_ref, p=primary, aliases=merged_aliases, now=now, by=updated_by,
                    )
            return WriteSummary(nodes_upserted=1, relations_upserted=removed)
        except GraphStoreUnavailableError:
            raise
        except Exception as exc:
            raise GraphStoreUnavailableError(f"实体合并失败：{exc}") from exc

    @staticmethod
    def _relink_edge(tx, course_ref: str, primary: str, other: str, edge: dict, now: str, *, direction: str) -> None:
        common = {
            "c": course_ref, "pri": primary, "other": other, "type": edge["type"],
            "raw": edge["raw_label"], "conf": edge["confidence"], "now": now,
        }
        if direction == "out":
            tx.run(
                """
                MATCH (pri:KnowledgeNode {course_ref: $c, name: $pri}),
                      (o:KnowledgeNode {course_ref: $c, name: $other})
                MERGE (pri)-[e:RELATES {course_ref: $c, source: $pri, target: $other, type: $type}]->(o)
                SET e.raw_label = $raw, e.confidence = $conf, e.updated_at = $now
                """,
                **common,
            )
        else:
            tx.run(
                """
                MATCH (o:KnowledgeNode {course_ref: $c, name: $other}),
                      (pri:KnowledgeNode {course_ref: $c, name: $pri})
                MERGE (o)-[e:RELATES {course_ref: $c, source: $other, target: $pri, type: $type}]->(pri)
                SET e.raw_label = $raw, e.confidence = $conf, e.updated_at = $now
                """,
                **common,
            )

    def update_relation(
        self,
        course_ref: str,
        source: str,
        target: str,
        *,
        rel_type: RelationType | None = None,
        raw_label: str | None = None,
        updated_by: str | None = None,
    ) -> bool:
        sets = ["r.updated_at = $now", "r.updated_by = $by"]
        params: dict = {"c": course_ref, "s": source, "t": target, "now": _now(), "by": updated_by}
        if rel_type is not None:
            sets.append("r.type = $type")
            params["type"] = rel_type.value
        if raw_label is not None:
            sets.append("r.raw_label = $raw_label")
            params["raw_label"] = raw_label
        try:
            with self._driver.session() as session:
                record = session.run(
                    f"""
                    MATCH (a:KnowledgeNode {{course_ref: $c, name: $s}})
                          -[r:RELATES]->(b:KnowledgeNode {{name: $t}})
                    SET {', '.join(sets)}
                    RETURN a.name AS source, b.name AS target
                    """,
                    **params,
                ).single()
            return record is not None
        except GraphStoreUnavailableError:
            raise
        except Exception as exc:
            raise GraphStoreUnavailableError(f"关系修正失败：{exc}") from exc

    def delete_relation(self, course_ref: str, source: str, target: str) -> bool:
        try:
            with self._driver.session() as session:
                record = session.run(
                    """
                    MATCH (a:KnowledgeNode {course_ref: $c, name: $s})
                          -[r:RELATES]->(b:KnowledgeNode {name: $t})
                    DELETE r
                    RETURN a.name AS source, b.name AS target
                    """,
                    c=course_ref, s=source, t=target,
                ).single()
            return record is not None
        except GraphStoreUnavailableError:
            raise
        except Exception as exc:
            raise GraphStoreUnavailableError(f"关系删除失败：{exc}") from exc

    # ── 单条 upsert（T2.5 人工维护入口），复用批量 MERGE 语句 ──────────────

    def upsert_node(self, node: KnowledgeNode) -> WriteSummary:
        return self.upsert_graph(
            KnowledgeGraph(course_ref=node.course_ref, nodes=[node], relations=[])
        )

    def upsert_relation(self, rel: KnowledgeRelation, course_ref: str) -> WriteSummary:
        return self.upsert_graph(
            KnowledgeGraph(course_ref=course_ref, nodes=[], relations=[rel])
        )


def build_repository() -> GraphRepository:
    """按配置装配 Neo4j 图谱仓储。"""
    return Neo4jGraphRepository(
        settings.neo4j_uri,
        settings.neo4j_username,
        settings.neo4j_password,
    )
