<script setup>
import { defineAsyncComponent, h, nextTick, ref, watch } from 'vue'
import { Tabs as ATabs, TabPane as ATabPane } from 'ant-design-vue'
import EntityMap from '@/components/EntityMap.vue'

// Cesium weighs ~1 MB gzipped and downloads static assets (Workers, Assets)
// on first import. Deferring it via defineAsyncComponent keeps the initial
// dashboard payload lean; the placeholder below fills the tab pane with a
// visible message while the chunk arrives so users don't stare at an empty
// panel until the globe finishes loading.
const SatelliteGlobe = defineAsyncComponent({
  loader: () => import('@/components/SatelliteGlobe.vue'),
  loadingComponent: {
    render: () =>
      h('div', { class: 'map-panel__loading' }, 'Loading 3D globe (Cesium)…')
  },
  errorComponent: {
    render: () =>
      h('div', { class: 'map-panel__loading' }, 'Failed to load the 3D globe')
  },
  delay: 0,
  timeout: 30_000
})

defineProps({
  vehicles: { type: Array, required: true },
  uavs: { type: Array, required: true },
  running: { type: Boolean, required: true }
})

const activeTab = ref('2d')

// Both Leaflet and Cesium size their canvas against the container on first
// paint. Switching between hidden tabs leaves the newly visible canvas at
// 0x0 or stale dimensions; a synthetic resize kicks their auto-resize path.
watch(activeTab, async () => {
  await nextTick()
  window.dispatchEvent(new Event('resize'))
})
</script>

<template>
  <div class="map-panel">
    <a-tabs
      v-model:active-key="activeTab"
      class="map-panel__tabs"
      size="small"
      :destroy-inactive-tab-pane="false"
    >
      <a-tab-pane key="2d" tab="2D Map">
        <div class="map-panel__pane">
          <EntityMap :vehicles="vehicles" :uavs="uavs" :running="running" />
        </div>
      </a-tab-pane>
      <a-tab-pane key="3d" tab="3D Satellites">
        <div class="map-panel__pane">
          <SatelliteGlobe />
        </div>
      </a-tab-pane>
    </a-tabs>
  </div>
</template>

<style scoped>
/* Single card look: outer container owns the border/shadow/background;
   the tab strip sits flush at the top with only a divider below, and the
   content pane fills the rest without a gap. Children (EntityMap,
   SatelliteGlobe, loading placeholder) have their own borders stripped
   below so we don't render two borders around the same content. */
.map-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  width: 100%;
  border: 2px solid #444;
  border-radius: 10px;
  overflow: hidden;
  background: #0a0f18;
  box-shadow: 0 4px 0 #2c3e50, 0 8px 16px rgba(0, 0, 0, 0.18);
}

.map-panel__tabs {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.map-panel :deep(.ant-tabs-nav) {
  margin: 0;
  padding: 0 6px;
  background: linear-gradient(180deg, #2a3340 0%, #1a2230 100%);
  border-bottom: 1px solid #3a4452;
  flex-shrink: 0;
}

.map-panel :deep(.ant-tabs-tab) {
  color: #9aa7b8 !important;
  padding: 6px 10px !important;
}

.map-panel :deep(.ant-tabs-tab-active .ant-tabs-tab-btn) {
  color: hsl(199, 88%, 66%) !important;
  text-shadow: none;
}

.map-panel :deep(.ant-tabs-ink-bar) {
  background: hsl(199, 88%, 66%) !important;
}

.map-panel :deep(.ant-tabs-content-holder) {
  flex: 1;
  min-height: 0;
  display: flex;
}

.map-panel :deep(.ant-tabs-content) {
  height: 100%;
  width: 100%;
}

.map-panel :deep(.ant-tabs-tabpane) {
  height: 100%;
  padding: 0;
}

.map-panel__pane {
  height: 100%;
  width: 100%;
  min-height: 260px;
  display: flex;
}

.map-panel__pane > * {
  flex: 1 1 auto;
}

/* MapPanel owns the outer border now, so children render borderless and
   without their own drop shadow to avoid a double-card effect. */
.map-panel__pane :deep(.entity-map),
.map-panel__pane :deep(.sat-globe) {
  border: none !important;
  border-radius: 0 !important;
  box-shadow: none !important;
  min-height: 0;
}

.map-panel__loading {
  flex: 1 1 auto;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 260px;
  background: #0a0f18;
  color: #9aa7b8;
  font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
  font-size: 13px;
}
</style>
