<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { AiUsageDaily } from '@/api/types'

const props = defineProps<{ daily: AiUsageDaily[] }>()
const chartRef = ref<HTMLDivElement | null>(null)

type ChartInstance = {
  setOption: (option: unknown, opts?: { notMerge?: boolean }) => void
  resize: () => void
  dispose: () => void
}

let chartInstance: ChartInstance | null = null
let echartsModule: Record<string, unknown> | null = null

async function renderChart() {
  if (!chartRef.value || props.daily.length === 0) return
  if (!echartsModule) {
    const echarts = await import('echarts/core')
    const { LineChart } = await import('echarts/charts')
    const { TooltipComponent, LegendComponent, GridComponent } = await import('echarts/components')
    const { CanvasRenderer } = await import('echarts/renderers')
    echarts.use([LineChart, TooltipComponent, LegendComponent, GridComponent, CanvasRenderer])
    echartsModule = echarts as unknown as Record<string, unknown>
  }
  if (!chartInstance) {
    const init = (echartsModule.init as (el: HTMLElement) => ChartInstance).bind(echartsModule)
    chartInstance = init(chartRef.value)
  }
  chartInstance.setOption(
    {
      tooltip: { trigger: 'axis' },
      legend: { data: ['调用', '成功'], bottom: 0, textStyle: { color: '#6b7280' } },
      grid: { left: 8, right: 16, top: 20, bottom: 32, containLabel: true },
      xAxis: {
        type: 'category',
        data: props.daily.map((row) => row.date.slice(5)),
        axisLine: { lineStyle: { color: '#d7dbe3' } },
        axisLabel: { color: '#6b7280' },
      },
      yAxis: {
        type: 'value',
        minInterval: 1,
        axisLabel: { color: '#6b7280' },
        splitLine: { lineStyle: { color: '#eef0f4' } },
      },
      series: [
        {
          name: '调用',
          type: 'line',
          smooth: true,
          data: props.daily.map((row) => row.calls),
          areaStyle: { opacity: 0.08 },
          itemStyle: { color: '#4f7cff' },
        },
        {
          name: '成功',
          type: 'line',
          smooth: true,
          data: props.daily.map((row) => row.successCalls),
          itemStyle: { color: '#2f9e75' },
        },
      ],
    },
    { notMerge: true },
  )
  chartInstance.resize()
}

function resizeChart() {
  chartInstance?.resize()
}

onMounted(() => {
  void renderChart()
  window.addEventListener('resize', resizeChart)
})

watch(() => props.daily, () => void renderChart(), { deep: true })

onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeChart)
  chartInstance?.dispose()
  chartInstance = null
})
</script>

<template>
  <div ref="chartRef" class="usage-trend"></div>
</template>

<style scoped>
.usage-trend {
  width: 100%;
  height: 220px;
}
</style>
