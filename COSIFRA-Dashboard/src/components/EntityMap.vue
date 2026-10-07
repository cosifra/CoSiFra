<script setup>
import { onMounted, onBeforeUnmount, ref, watch, shallowRef } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const props = defineProps({
  vehicles: { type: Array, default: () => [] },
  uavs: { type: Array, default: () => [] },
  running: { type: Boolean, default: false }
})

const mapRoot = ref(null)
const mapInstance = shallowRef(null)
const vehicleLayer = shallowRef(null)
const uavLayer = shallowRef(null)
const vehicleMarkers = new Map()
const uavMarkers = new Map()
const mapReady = ref(false)
const hasAutoFittedThisRun = ref(false)

const VEHICLE_STYLE = {
  radius: 3,
  color: '#7c5cff',
  fillColor: '#7c5cff',
  fillOpacity: 0.85,
  weight: 0,
  interactive: false
}

const UAV_STYLE = {
  radius: 6,
  color: '#0044ff',
  fillColor: '#3388ff',
  fillOpacity: 0.9,
  weight: 2
}

const FALLBACK_CENTER = [49.5743, 11.0165]
const FALLBACK_BOUNDS = [
  [49.5608, 10.9982],
  [49.5878, 11.0348]
]

async function loadMapInfo() {
  try {
    const res = await fetch('/api/map/info')
    if (!res.ok) return null
    const info = await res.json()
    return {
      center: [info.center.lat, info.center.lon],
      bounds: [
        [info.bounds.sw.lat, info.bounds.sw.lon],
        [info.bounds.ne.lat, info.bounds.ne.lon]
      ]
    }
  } catch {
    return null
  }
}

onMounted(async () => {
  const info = (await loadMapInfo()) ?? { center: FALLBACK_CENTER, bounds: FALLBACK_BOUNDS }

  const map = L.map(mapRoot.value, {
    center: info.center,
    zoom: 14,
    zoomControl: true,
    preferCanvas: true,
    attributionControl: true,
    worldCopyJump: false
  })

  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    subdomains: 'abc',
    maxZoom: 19,
    crossOrigin: true
  }).addTo(map)

  const bounds = L.latLngBounds(info.bounds)
  map.fitBounds(bounds, { padding: [10, 10] })

  // Canvas renderer keeps ~1000 vehicle markers cheap (single <canvas>
  // repaint per frame instead of one SVG element per vehicle).
  const canvas = L.canvas({ padding: 0.2 })
  vehicleLayer.value = L.layerGroup([], { renderer: canvas }).addTo(map)
  uavLayer.value = L.layerGroup([], { renderer: canvas }).addTo(map)

  mapInstance.value = map
  mapReady.value = true
})

onBeforeUnmount(() => {
  if (mapInstance.value) {
    mapInstance.value.remove()
    mapInstance.value = null
  }
  vehicleMarkers.clear()
  uavMarkers.clear()
})

function syncMarkers(items, markerMap, layer, style, buildTooltip) {
  if (!layer) return
  const seen = new Set()
  for (const item of items) {
    if (typeof item.lat !== 'number' || typeof item.lon !== 'number') continue
    seen.add(item.id)
    const existing = markerMap.get(item.id)
    if (existing) {
      existing.setLatLng([item.lat, item.lon])
      if (buildTooltip) existing.setTooltipContent(buildTooltip(item))
    } else {
      const marker = L.circleMarker([item.lat, item.lon], style)
      if (buildTooltip) {
        marker.bindTooltip(buildTooltip(item), { sticky: true, direction: 'top' })
      }
      layer.addLayer(marker)
      markerMap.set(item.id, marker)
    }
  }
  for (const [id, marker] of markerMap) {
    if (!seen.has(id)) {
      layer.removeLayer(marker)
      markerMap.delete(id)
    }
  }
}

function maybeAutoFitToEntities() {
  if (hasAutoFittedThisRun.value || !mapReady.value || !mapInstance.value) return
  const points = [...props.vehicles, ...props.uavs]
    .filter((item) => typeof item.lat === 'number' && typeof item.lon === 'number')
    .map((item) => [item.lat, item.lon])
  if (!points.length) return

  hasAutoFittedThisRun.value = true
  mapInstance.value.flyToBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: 17, duration: 0.75 })
}

watch(
  () => props.vehicles,
  (list) => {
    if (!mapReady.value) return
    syncMarkers(list, vehicleMarkers, vehicleLayer.value, VEHICLE_STYLE, null)
    maybeAutoFitToEntities()
  },
  { deep: false }
)

watch(
  () => props.uavs,
  (list) => {
    if (!mapReady.value) return
    syncMarkers(
      list,
      uavMarkers,
      uavLayer.value,
      UAV_STYLE,
      (u) => `<strong>${u.id}</strong><br/>alt ${u.alt} m &middot; ${u.speed} m/s`
    )
    maybeAutoFitToEntities()
  },
  { deep: false }
)

watch(
  () => props.running,
  (isRunning) => {
    if (!mapReady.value) return
    if (isRunning) {
      hasAutoFittedThisRun.value = false
      return
    }
    vehicleLayer.value?.clearLayers()
    uavLayer.value?.clearLayers()
    vehicleMarkers.clear()
    uavMarkers.clear()
  }
)
</script>

<template>
  <div class="entity-map">
    <div ref="mapRoot" class="entity-map__canvas"></div>
    <div class="entity-map__legend" v-if="mapReady">
      <span class="legend-dot legend-dot--vehicle" aria-hidden="true" />
      <span class="legend-label">Vehicles ({{ vehicles.length }})</span>
      <span class="legend-dot legend-dot--uav" aria-hidden="true" />
      <span class="legend-label">UAVs ({{ uavs.length }})</span>
    </div>
    <div v-if="!running && vehicles.length === 0 && uavs.length === 0" class="entity-map__hint">
      Start a simulation to see live positions
    </div>
  </div>
</template>

<style scoped>
.entity-map {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 300px;
  border-radius: 10px;
  overflow: hidden;
  border: 2px solid #444;
  box-shadow: 0 4px 0 #2c3e50, 0 8px 16px rgba(0, 0, 0, 0.18);
  background: #0f1520;
}

.entity-map__canvas {
  position: absolute;
  inset: 0;
  z-index: 1;
}

.entity-map__legend {
  position: absolute;
  bottom: 8px;
  left: 8px;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 10px;
  background: rgba(15, 21, 32, 0.85);
  border: 1px solid #3a4452;
  border-radius: 999px;
  color: #cfd9e6;
  font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
  font-size: 11px;
  pointer-events: none;
}

.legend-dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.legend-dot--vehicle {
  background: #7c5cff;
}

.legend-dot--uav {
  background: #3388ff;
  border: 1px solid #0044ff;
}

.legend-label {
  color: #cfd9e6;
}

.entity-map__hint {
  position: absolute;
  inset: 0;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #9aa7b8;
  font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
  font-size: 13px;
  background: rgba(15, 21, 32, 0.35);
  pointer-events: none;
}
</style>

<style>
/* Leaflet's attribution/zoom controls target dark theme. Global styles because
   Leaflet renders these into elements outside the scoped tree. */
.leaflet-container {
  background: #0f1520 !important;
  font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
}

.leaflet-control-attribution {
  background: rgba(15, 21, 32, 0.85) !important;
  color: #9aa7b8 !important;
  font-size: 10px !important;
}

.leaflet-control-attribution a {
  color: hsl(199, 88%, 66%) !important;
}

.leaflet-control-zoom a {
  background: #1a2230 !important;
  color: #cfd9e6 !important;
  border-color: #3a4452 !important;
}

.leaflet-control-zoom a:hover {
  background: #2a3340 !important;
  color: hsl(199, 88%, 66%) !important;
}

.leaflet-tooltip {
  background: #1a2230 !important;
  color: #ececec !important;
  border: 1px solid #3a4452 !important;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.4) !important;
}

.leaflet-tooltip-top:before,
.leaflet-tooltip-bottom:before,
.leaflet-tooltip-left:before,
.leaflet-tooltip-right:before {
  border-top-color: #3a4452 !important;
  border-bottom-color: #3a4452 !important;
}
</style>
