/** 通用展示格式化：字节、计数、耗时与分页页数。失败/缺失值统一回退占位符，不冒充 0。 */

/** 字节数 → 可读大小（B/KB/MB）；缺失值返回占位符。 */
export function formatSize(bytes: number | null | undefined): string {
  if (bytes == null || Number.isNaN(Number(bytes))) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

/** 计数 → 千分位分组；缺失或非数字返回占位符。 */
export function formatCount(value: number | null | undefined): string {
  if (value == null || Number.isNaN(Number(value))) return '—'
  return new Intl.NumberFormat('zh-CN').format(Number(value))
}

/** 耗时（毫秒）→ 可读字符串；缺失返回占位符。 */
export function formatDurationMs(ms: number | null | undefined): string {
  if (ms == null || Number.isNaN(Number(ms))) return '—'
  return `${Number(ms).toFixed(0)} ms`
}

/** 由总数与每页大小计算页数，至少 1 页。 */
export function totalPages(total: number, size: number): number {
  const safeSize = size > 0 ? size : 1
  return Math.max(1, Math.ceil(Math.max(0, total) / safeSize))
}
