<script setup>
import { computed, provide } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  TitleComponent
} from 'echarts/components'
import VChart, { THEME_KEY } from 'vue-echarts'
import { SIMULATOR_DEFS } from '@/stores/simulation'

use([
  CanvasRenderer,
  LineChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  TitleComponent
])

provide(THEME_KEY, 'dark')

const props = defineProps({
  history: { type: Object, required: true }
})

const legendData = SIMULATOR_DEFS.map((def) => def.name)
const colorMap = SIMULATOR_DEFS.reduce((acc, def) => {
  acc[def.name] = def.accent
  return acc
}, {})

function seriesFor(metric, tooltipUnit) {
  return SIMULATOR_DEFS.map((def) => ({
    name: def.name,
    type: 'line',
    showSymbol: false,
    smooth: false,
    lineStyle: { width: 1.6 },
    itemStyle: { color: def.accent },
    emphasis: { focus: 'series' },
    data: props.history[def.metricsKey]?.[metric] ?? [],
    tooltip: { valueFormatter: (v) => (v == null ? '-' : `${v.toFixed(2)} ${tooltipUnit}`) }
  }))
}

function baseOption(title, yLabel, yFormatter, series, minAxisMax) {
  return {
    backgroundColor: 'transparent',
    animation: false,
    color: SIMULATOR_DEFS.map((def) => def.accent),
    title: {
      text: title,
      left: 8,
      top: 4,
      textStyle: { color: '#cfd9e6', fontSize: 12, fontWeight: 600 }
    },
    tooltip: {
      trigger: 'axis',
      confine: true,
      backgroundColor: '#1a2230',
      borderColor: '#3a4452',
      textStyle: { color: '#ececec', fontSize: 11 },
      axisPointer: { lineStyle: { color: '#3a4452' } }
    },
    legend: {
      data: legendData,
      bottom: 4,
      textStyle: { color: '#cfd9e6', fontSize: 10 },
      inactiveColor: '#5a6678',
      itemWidth: 10,
      itemHeight: 6
    },
    grid: { left: 42, right: 12, top: 28, bottom: 40, containLabel: false },
    xAxis: {
      type: 'time',
      axisLine: { lineStyle: { color: '#3a4452' } },
      axisLabel: { color: '#9aa7b8', fontSize: 10, hideOverlap: true },
      splitLine: { show: false }
    },
    yAxis: {
      type: 'value',
      name: yLabel,
      nameTextStyle: { color: '#9aa7b8', fontSize: 10, align: 'left' },
      axisLine: { lineStyle: { color: '#3a4452' } },
      axisLabel: { color: '#9aa7b8', fontSize: 10, formatter: yFormatter },
      splitLine: { lineStyle: { color: '#2a3340' } },
      min: 0,
      // Prevents the axis from collapsing to [0, 0] when every series is
      // exactly zero (e.g. network KB/s while no traffic flows). Without a
      // floor the line would render on top of the x-axis and look empty.
      max: (v) => Math.max(v.max ?? 0, minAxisMax)
    },
    series
  }
}

// ECharts may pick tick values through floating-point division of the axis
// range (e.g. 173.12345678901234 KB/s), which then overflows the y-axis label
// gutter and pushes the plot area to the right. Round to at most three
// decimals and drop trailing zeros so short labels stay short.
function trimNumber(v) {
  if (v == null || Number.isNaN(v)) return '-'
  return Number(v).toFixed(3).replace(/\.?0+$/, '')
}

const cpuOption = computed(() =>
  baseOption(
    'CPU %',
    '%',
    (v) => `${trimNumber(v)}%`,
    seriesFor('cpu', '%'),
    5
  )
)

const memOption = computed(() =>
  baseOption(
    'Memory (MB)',
    'MB',
    (v) => trimNumber(v),
    seriesFor('mem', 'MB'),
    50
  )
)

const netOption = computed(() =>
  baseOption(
    'Network (KB/s)',
    'KB/s',
    (v) => trimNumber(v),
    seriesFor('net', 'KB/s'),
    1
  )
)

const hasAnyData = computed(() =>
  Object.values(props.history).some((bucket) =>
    bucket.cpu.length > 0 || bucket.mem.length > 0 || bucket.net.length > 0
  )
)
</script>

<template>
  <div class="metrics-charts">
    <div v-if="!hasAnyData" class="metrics-charts__empty">
      Waiting for the first metrics sample from the backend
    </div>
    <template v-else>
      <div class="metrics-charts__panel">
        <v-chart class="metrics-charts__chart" :option="cpuOption" autoresize />
      </div>
      <div class="metrics-charts__panel">
        <v-chart class="metrics-charts__chart" :option="memOption" autoresize />
      </div>
      <div class="metrics-charts__panel">
        <v-chart class="metrics-charts__chart" :option="netOption" autoresize />
      </div>
    </template>
  </div>
</template>

<style scoped>
.metrics-charts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  width: 100%;
  height: 100%;
  min-height: 240px;
  padding: 8px 4px;
  box-sizing: border-box;
}

.metrics-charts__panel {
  background: #0f1520;
  border: 1px solid #3a4452;
  border-radius: 8px;
  overflow: hidden;
  min-height: 0;
  min-width: 0;
  display: flex;
}

.metrics-charts__chart {
  flex: 1 1 auto;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
}

.metrics-charts__empty {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #9aa7b8;
  font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
  font-size: 13px;
}

@media (max-width: 980px) {
  .metrics-charts {
    grid-template-columns: 1fr;
  }
}
</style>
