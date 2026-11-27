import { describe, expect, it } from 'vitest'
import { formatCount, formatDurationMs, formatSize, totalPages } from '@/utils/format'

describe('formatSize', () => {
  it('缺失值返回占位符', () => {
    expect(formatSize(null)).toBe('—')
    expect(formatSize(undefined)).toBe('—')
  })

  it('按 B/KB/MB 分级', () => {
    expect(formatSize(512)).toBe('512 B')
    expect(formatSize(2048)).toBe('2.0 KB')
    expect(formatSize(5 * 1024 * 1024)).toBe('5.0 MB')
  })
})

describe('formatCount', () => {
  it('缺失值返回占位符', () => {
    expect(formatCount(null)).toBe('—')
    expect(formatCount(undefined)).toBe('—')
  })

  it('千分位分组', () => {
    expect(formatCount(1234)).toBe('1,234')
    expect(formatCount(1234567)).toBe('1,234,567')
  })
})

describe('formatDurationMs', () => {
  it('缺失值返回占位符', () => {
    expect(formatDurationMs(null)).toBe('—')
  })

  it('取整加单位', () => {
    expect(formatDurationMs(1500)).toBe('1500 ms')
  })
})

describe('totalPages', () => {
  it('空结果至少一页', () => {
    expect(totalPages(0, 20)).toBe(1)
  })

  it('按每页大小向上取整', () => {
    expect(totalPages(40, 20)).toBe(2)
    expect(totalPages(41, 20)).toBe(3)
  })

  it('非法页大小兜底', () => {
    expect(totalPages(41, 0)).toBe(41)
  })
})
