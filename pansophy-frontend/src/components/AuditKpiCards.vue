<script setup lang="ts">
import type { AuditKpi } from '@/api/types'

defineProps<{ kpi: AuditKpi | null }>()
</script>

<template>
  <div class="card-grid">
    <div class="placeholder-card">
      <span class="placeholder-hint">总数</span>
      <strong>{{ kpi?.total ?? 0 }}</strong>
    </div>
    <div class="placeholder-card">
      <span class="placeholder-hint">成功 / 失败</span>
      <strong>{{ kpi?.success ?? 0 }} / {{ kpi?.failed ?? 0 }}</strong>
    </div>
    <div class="placeholder-card">
      <span class="placeholder-hint">成功率</span>
      <strong>{{ kpi ? `${kpi.successRate.toFixed(1)}%` : '—' }}</strong>
    </div>
    <div class="placeholder-card">
      <span class="placeholder-hint">今日</span>
      <strong>{{ kpi?.today ?? 0 }}</strong>
    </div>
    <div class="placeholder-card">
      <span class="placeholder-hint">近 7 天</span>
      <strong>{{ kpi?.last7Days ?? 0 }}</strong>
    </div>
  </div>
</template>
