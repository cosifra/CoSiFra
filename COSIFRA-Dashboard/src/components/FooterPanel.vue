<script setup>
import { nextTick, ref, watch } from 'vue'
import { Card as ACard, Tabs as ATabs, TabPane as ATabPane } from 'ant-design-vue'
import TerminalOutput from '@/components/TerminalOutput.vue'
import MetricsCharts from '@/components/MetricsCharts.vue'
import SimulationMetrics from '@/components/SimulationMetrics.vue'

defineProps({
  logs: { type: Array, required: true },
  metricsHistory: { type: Object, required: true },
  simMetricsHistory: { type: Object, required: true }
})

const activeTab = ref('terminal')

// ECharts sizes its canvas from the container on first paint. Because the
// chart tabs start hidden, their canvases initialise at 0x0 and stay blank
// until something triggers a resize. Firing a synthetic resize on the next
// tick after a tab switch makes vue-echarts' `autoresize` pick up the new
// dimensions.
watch(activeTab, async (tab) => {
  if (tab !== 'simulation' && tab !== 'container') return
  await nextTick()
  window.dispatchEvent(new Event('resize'))
})
</script>

<template>
  <ACard
    :bordered="false"
    class="footer-panel"
    :body-style="{
      padding: 0,
      flex: 1,
      minHeight: 0,
      overflow: 'hidden',
      display: 'flex',
      flexDirection: 'column'
    }"
  >
    <a-tabs
      v-model:active-key="activeTab"
      class="footer-panel__tabs"
      size="small"
      :destroy-inactive-tab-pane="false"
    >
      <a-tab-pane key="terminal" tab="Terminal">
        <TerminalOutput :logs="logs" bare />
      </a-tab-pane>
      <a-tab-pane key="simulation" tab="Simulation">
        <SimulationMetrics :history="simMetricsHistory" />
      </a-tab-pane>
      <a-tab-pane key="container" tab="Container">
        <MetricsCharts :history="metricsHistory" />
      </a-tab-pane>
    </a-tabs>
  </ACard>
</template>

<style scoped>
.footer-panel {
  background: var(--terminal-bg) !important;
  border: 2px solid #2a2a2a !important;
  border-radius: 8px !important;
  box-shadow: 0 4px 0 #1a1a1a, 0 8px 16px rgba(0, 0, 0, 0.18);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-height: 220px;
  max-height: 300px;
}

.footer-panel__tabs {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.footer-panel :deep(.ant-tabs-nav) {
  margin: 0;
  padding: 0 10px;
  background: linear-gradient(180deg, #2a3340 0%, #1a2230 100%);
  border-bottom: 1px solid #444;
  flex-shrink: 0;
}

.footer-panel :deep(.ant-tabs-tab) {
  color: #9aa7b8 !important;
  padding: 8px 10px !important;
}

.footer-panel :deep(.ant-tabs-tab-active .ant-tabs-tab-btn) {
  color: hsl(199, 88%, 66%) !important;
  text-shadow: none;
}

.footer-panel :deep(.ant-tabs-ink-bar) {
  background: hsl(199, 88%, 66%) !important;
}

.footer-panel :deep(.ant-tabs-content-holder) {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.footer-panel :deep(.ant-tabs-content) {
  height: 100%;
}

.footer-panel :deep(.ant-tabs-tabpane) {
  height: 100%;
  padding: 0;
}
</style>
