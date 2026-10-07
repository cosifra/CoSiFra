<script setup>
import { computed, provide } from 'vue'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart, BarChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  TitleComponent,
  MarkLineComponent
} from 'echarts/components'
import VChart, { THEME_KEY } from 'vue-echarts'

use([
  CanvasRenderer,
  LineChart,
  BarChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  TitleComponent,
  MarkLineComponent
])

provide(THEME_KEY, 'dark')

const props = defineProps({
  history: { type: Object, required: true }
})

const VEHICLE_COLOR = '#7c5cff'
const UAV_COLOR = '#00bcd4'
const RTF_COLOR = '#66bb6a'

// ECharts derives tick values from the data range with floating-point maths,
// so a max of e.g. 1.4 produces labels like 1.1666666666666667. Round to at
// most three decimals and drop trailing zeros so labels stay compact and the
// y-axis gutter does not steal chart width.
function trimNumber(v) {
  if (v == null || Number.isNaN(v)) return '-'
  return Number(v).toFixed(3).replace(/\.?0+$/, '')
}

// Distinct hues so overlapping UAV altitude tracks remain readable.
const UAV_PALETTE = [
  '#00bcd4', '#0288d1', '#5c6bc0', '#7e57c2', '#26a69a',
  '#66bb6a', '#ffca28', '#ff7043', '#ef5350', '#ec407a'
]

function baseOption(title, { yLabel, yFormatter, minAxisMax = 1, series, xAxis, legend } = {}) {
  return {
    backgroundColor: 'transparent',
    animation: false,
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
    legend: legend ?? { show: false },
    grid: { left: 44, right: 12, top: 28, bottom: legend?.data ? 32 : 20, containLabel: false },
    xAxis: xAxis ?? {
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
      max: (v) => Math.max(v.max ?? 0, minAxisMax)
    },
    series
  }
}

const vehiclesOption = computed(() =>
  baseOption('Active vehicles', {
    yLabel: 'count',
    yFormatter: (v) => trimNumber(v),
    minAxisMax: 5,
    series: [
      {
        name: 'Vehicles',
        type: 'line',
        showSymbol: false,
        lineStyle: { width: 1.8, color: VEHICLE_COLOR },
        areaStyle: { color: 'rgba(124, 92, 255, 0.15)' },
        data: props.history.vehicleCount,
        tooltip: { valueFormatter: (v) => (v == null ? '-' : `${Math.round(v)}`) }
      }
    ]
  })
)

const uavsOption = computed(() =>
  baseOption('Active UAVs', {
    yLabel: 'count',
    yFormatter: (v) => trimNumber(v),
    minAxisMax: 3,
    series: [
      {
        name: 'UAVs',
        type: 'line',
        showSymbol: false,
        lineStyle: { width: 1.8, color: UAV_COLOR },
        areaStyle: { color: 'rgba(0, 188, 212, 0.15)' },
        data: props.history.uavCount,
        tooltip: { valueFormatter: (v) => (v == null ? '-' : `${Math.round(v)}`) }
      }
    ]
  })
)

const avgSpeedOption = computed(() =>
  baseOption('Avg vehicle speed', {
    yLabel: 'km/h',
    yFormatter: (v) => trimNumber(v),
    minAxisMax: 10,
    series: [
      {
        name: 'Avg speed',
        type: 'line',
        showSymbol: false,
        lineStyle: { width: 1.8, color: VEHICLE_COLOR },
        data: props.history.avgSpeed,
        tooltip: { valueFormatter: (v) => (v == null ? '-' : `${v.toFixed(1)} km/h`) }
      }
    ]
  })
)

const speedHistogramOption = computed(() => {
  const data = props.history.speedHistogram ?? []
  return baseOption('Speed distribution', {
    yLabel: 'count',
    yFormatter: (v) => trimNumber(v),
    minAxisMax: 5,
    xAxis: {
      type: 'category',
      data: data.map((d) => d.bin),
      axisLine: { lineStyle: { color: '#3a4452' } },
      axisLabel: { color: '#9aa7b8', fontSize: 10 },
      axisTick: { show: false }
    },
    series: [
      {
        name: 'Vehicles',
        type: 'bar',
        barMaxWidth: 32,
        itemStyle: {
          color: VEHICLE_COLOR,
          borderRadius: [3, 3, 0, 0]
        },
        data: data.map((d) => d.count),
        tooltip: { valueFormatter: (v) => `${v} vehicles` }
      }
    ]
  })
})

const uavAltitudeOption = computed(() => {
  const tracks = props.history.uavAltitudes ?? {}
  const ids = Object.keys(tracks).sort()
  const showLegend = ids.length > 0 && ids.length <= 6
  const series = ids.map((id, i) => ({
    name: `UAV ${id}`,
    type: 'line',
    showSymbol: false,
    lineStyle: { width: 1.4, color: UAV_PALETTE[i % UAV_PALETTE.length] },
    data: tracks[id].series,
    tooltip: { valueFormatter: (v) => (v == null ? '-' : `${v.toFixed(1)} m`) }
  }))
  if (series.length === 0) {
    series.push({
      name: 'Avg altitude',
      type: 'line',
      showSymbol: false,
      lineStyle: { width: 1.6, color: UAV_COLOR },
      data: props.history.uavAvgAlt,
      tooltip: { valueFormatter: (v) => (v == null ? '-' : `${v.toFixed(1)} m`) }
    })
  }
  return baseOption('UAV altitudes', {
    yLabel: 'm',
    yFormatter: (v) => trimNumber(v),
    minAxisMax: 20,
    legend: showLegend
      ? {
          data: ids.map((id) => `UAV ${id}`),
          bottom: 0,
          textStyle: { color: '#cfd9e6', fontSize: 10 },
          inactiveColor: '#5a6678',
          itemWidth: 10,
          itemHeight: 6
        }
      : { show: false },
    series
  })
})

const rtfOption = computed(() =>
  baseOption('Real-time factor', {
    yLabel: 'x',
    yFormatter: (v) => `${trimNumber(v)}x`,
    minAxisMax: 1.2,
    series: [
      {
        name: 'RTF',
        type: 'line',
        showSymbol: false,
        lineStyle: { width: 1.8, color: RTF_COLOR },
        areaStyle: { color: 'rgba(102, 187, 106, 0.12)' },
        data: props.history.rtf,
        tooltip: {
          valueFormatter: (v) =>
            v == null ? '-' : `${v.toFixed(2)}x (${v >= 1 ? 'real-time' : 'slower than real-time'})`
        },
        // Reference line at 1.0 marks the threshold between sim keeping up
        // (>=1) and sim lagging behind wall clock (<1).
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { color: RTF_COLOR, type: 'dashed', opacity: 0.6 },
          label: { color: '#9aa7b8', fontSize: 10 },
          data: [{ yAxis: 1, name: 'real-time' }]
        }
      }
    ]
  })
)

const hasData = computed(() => {
  const h = props.history
  return (
    (h.vehicleCount?.length ?? 0) > 0 ||
    (h.uavCount?.length ?? 0) > 0 ||
    (h.avgSpeed?.length ?? 0) > 0
  )
})
</script>

<template>
  <div class="sim-metrics">
    <div v-if="!hasData" class="sim-metrics__empty">
      Start a simulation to populate the mobility charts
    </div>
    <template v-else>
      <div class="sim-metrics__panel">
        <v-chart class="sim-metrics__chart" :option="vehiclesOption" autoresize />
      </div>
      <div class="sim-metrics__panel">
        <v-chart class="sim-metrics__chart" :option="avgSpeedOption" autoresize />
      </div>
      <div class="sim-metrics__panel">
        <v-chart class="sim-metrics__chart" :option="speedHistogramOption" autoresize />
      </div>
      <div class="sim-metrics__panel">
        <v-chart class="sim-metrics__chart" :option="uavsOption" autoresize />
      </div>
      <div class="sim-metrics__panel">
        <v-chart class="sim-metrics__chart" :option="uavAltitudeOption" autoresize />
      </div>
      <div class="sim-metrics__panel">
        <v-chart class="sim-metrics__chart" :option="rtfOption" autoresize />
      </div>
    </template>
  </div>
</template>

<style scoped>
.sim-metrics {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  grid-template-rows: repeat(2, minmax(0, 1fr));
  gap: 10px;
  width: 100%;
  height: 100%;
  min-height: 240px;
  padding: 8px 4px;
  box-sizing: border-box;
}

.sim-metrics__panel {
  background: #0f1520;
  border: 1px solid #3a4452;
  border-radius: 8px;
  overflow: hidden;
  min-height: 0;
  min-width: 0;
  display: flex;
}

.sim-metrics__chart {
  flex: 1 1 auto;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
}

.sim-metrics__empty {
  grid-column: 1 / -1;
  grid-row: 1 / -1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #9aa7b8;
  font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
  font-size: 13px;
}

@media (max-width: 1200px) {
  .sim-metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    grid-template-rows: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 720px) {
  .sim-metrics {
    grid-template-columns: 1fr;
    grid-template-rows: repeat(6, minmax(180px, auto));
  }
}
</style>
