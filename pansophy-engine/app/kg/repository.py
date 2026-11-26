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
    return {
        "name": node.name,
        "type": node.type.value,
        "definition": node.definition,
        "aliases": node.aliases,
        "chapter": node.chapter,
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


@runtime_checkable
class GraphRepository(Protocol):
    """图谱存储统一接口：候选图谱持久化与连接释放。"""

    def upsert_graph(self, graph: KnowledgeGraph) -> WriteSummary:
        """增量 MERGE 节点与关系，返回写入摘要。"""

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
                            k.chapter = n.chapter,
                            k.order_index = n.order_index,
                            k.status = n.status,
                            k.chapter_ref = n.chapter_ref,
                            k.prov_doc = n.prov_doc,
                            k.prov_section = n.prov_section,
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


def build_repository() -> GraphRepository:
    """按配置装配 Neo4j 图谱仓储。"""
    return Neo4jGraphRepository(
        settings.neo4j_uri,
        settings.neo4j_username,
        settings.neo4j_password,
    )
