<script setup>
import { onMounted, onBeforeUnmount, ref, computed } from 'vue'
import { storeToRefs } from 'pinia'
import * as Cesium from 'cesium'
import 'cesium/Build/Cesium/Widgets/widgets.css'
import * as satellite from 'satellite.js'
import { useSimulationStore } from '@/stores/simulation'

const store = useSimulationStore()
const { simProgressSnapshot, running } = storeToRefs(store)

const globeRoot = ref(null)
const satCount = ref(0)
const currentSimTime = ref(null)
const currentUtc = ref(null)
const scenarioSource = ref(null)
const status = ref('loading')

// Cesium and satellite.js structures are large mutable objects that Vue
// should not proxy. Keep them out of reactive refs to avoid pointless deep
// tracking (Cesium in particular deep-tracks Cartesian3 vectors otherwise).
let viewer = null
let epochUtcMs = null
let satellites = []
let satEntities = new Map()
let orbitEntities = new Map()
let tickerId = null
let resizeObserver = null

async function fetchScenario() {
  try {
    const res = await fetch('/api/satellites')
    if (!res.ok) {
      // 404 typically means the backend hasn't been restarted since the
      // endpoint was added. Signal that specifically so the UI can prompt
      // the user instead of the generic "no satellites" message.
      return { error: res.status === 404 ? 'endpoint-missing' : `http-${res.status}` }
    }
    return await res.json()
  } catch {
    return { error: 'network' }
  }
}

// Sim clock: at last progress log tick we saw `snap.simTime` seconds of
// simulated time; interpolate forward with wall-clock delta so the globe
// keeps moving between progress log lines (which arrive at ~1 Hz).
function currentSimSeconds() {
  const snap = simProgressSnapshot.value
  if (snap.updatedAt === 0) return 0
  return snap.simTime + (Date.now() - snap.updatedAt) / 1000
}

function currentSimUtcDate() {
  const secs = currentSimSeconds()
  if (epochUtcMs == null) {
    // Fall back to wall clock if the scenario file lacks a UTC epoch. The
    // TLE will still propagate correctly, just against real time.
    return new Date()
  }
  return new Date(epochUtcMs + secs * 1000)
}

// Cache satrec + orbit sample cache per satellite (indexed to survive
// scenario reloads).
function buildOrbitPolyline(satrec, startMs, periodMinutes) {
  const positions = []
  const stepSec = 30
  const totalSec = periodMinutes * 60
  for (let s = 0; s <= totalSec; s += stepSec) {
    const t = new Date(startMs + s * 1000)
    const gmst = satellite.gstime(t)
    const p = satellite.propagate(satrec, t)
    if (!p?.position) continue
    const geo = satellite.eciToGeodetic(p.position, gmst)
    positions.push(
      Cesium.Cartesian3.fromDegrees(
        satellite.degreesLong(geo.longitude),
        satellite.degreesLat(geo.latitude),
        geo.height * 1000
      )
    )
  }
  return positions
}

function updateSatellites() {
  if (!viewer || satellites.length === 0) return
  const now = currentSimUtcDate()
  currentSimTime.value = currentSimSeconds()
  currentUtc.value = now.toISOString()
  const gmst = satellite.gstime(now)
  for (const sat of satellites) {
    const propagated = satellite.propagate(sat.satrec, now)
    if (!propagated?.position) continue
    const geo = satellite.eciToGeodetic(propagated.position, gmst)
    const lon = satellite.degreesLong(geo.longitude)
    const lat = satellite.degreesLat(geo.latitude)
    const alt = geo.height * 1000
    const cartesian = Cesium.Cartesian3.fromDegrees(lon, lat, alt)
    const entity = satEntities.get(sat.id)
    if (entity) {
      entity.position = cartesian
      entity.description = `<div style="font-family:monospace">
        <div><strong>${sat.name}</strong></div>
        <div>lat: ${lat.toFixed(3)}°</div>
        <div>lon: ${lon.toFixed(3)}°</div>
        <div>alt: ${(alt / 1000).toFixed(1)} km</div>
      </div>`
    }
  }
}

async function initViewer() {
  status.value = 'loading'

  // Silence the Ion default-token banner: our imagery + terrain come from
  // sources that do not require Cesium Ion. Setting an empty token also
  // prevents Cesium from silently trying to fetch Ion assets in the
  // background (which would fail against the empty token).
  Cesium.Ion.defaultAccessToken = ''

  const hiddenCreditContainer = document.createElement('div')
  hiddenCreditContainer.style.display = 'none'

  viewer = new Cesium.Viewer(globeRoot.value, {
    baseLayer: Cesium.ImageryLayer.fromProviderAsync(
      Promise.resolve(
        new Cesium.UrlTemplateImageryProvider({
          // Same tile source as the 2D map (EntityMap.vue) - free, no API key.
          url: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
          subdomains: 'abc',
          credit: '© OpenStreetMap contributors',
          maximumLevel: 19
        })
      )
    ),
    baseLayerPicker: false,
    geocoder: false,
    homeButton: false,
    sceneModePicker: false,
    navigationHelpButton: false,
    timeline: false,
    animation: false,
    fullscreenButton: false,
    selectionIndicator: false,
    infoBox: true,
    creditContainer: hiddenCreditContainer
  })
  viewer.terrainProvider = new Cesium.EllipsoidTerrainProvider()
  viewer.scene.globe.enableLighting = false
  viewer.scene.backgroundColor = Cesium.Color.fromCssColorString('#0a0f18')
  viewer.scene.skyBox.destroy()
  viewer.scene.skyBox = undefined
  viewer.scene.sun.destroy()
  viewer.scene.sun = undefined
  viewer.scene.moon.destroy()
  viewer.scene.moon = undefined
  viewer.scene.skyAtmosphere.show = false

  // Container-size changes (tab switch, window resize, right-column resize)
  // don't propagate to Cesium automatically until they cause a canvas
  // reflow. Observe the container and call viewer.resize() directly so the
  // globe fills the pane the moment the user switches to this tab.
  resizeObserver = new ResizeObserver(() => {
    if (viewer) viewer.resize()
  })
  resizeObserver.observe(globeRoot.value)

  const scenario = await fetchScenario()
  if (scenario?.error === 'endpoint-missing') {
    status.value = 'no-endpoint'
    return
  }
  if (!scenario || scenario.error) {
    status.value = 'fetch-error'
    return
  }
  if (!Array.isArray(scenario.satellites) || scenario.satellites.length === 0) {
    status.value = 'no-satellites'
    return
  }

  epochUtcMs = scenario.epoch_utc ? new Date(scenario.epoch_utc).getTime() : null
  scenarioSource.value = scenario.source
  satCount.value = scenario.satellites.length

  satellites = scenario.satellites
    .map((s) => {
      try {
        return { ...s, satrec: satellite.twoline2satrec(s.line1, s.line2) }
      } catch {
        return null
      }
    })
    .filter(Boolean)

  // One entity per sat: a bright point + label + fixed orbit trace covering
  // the next full orbital revolution (period is derived from mean motion in
  // the TLE, so a 15.7 rev/day satellite gets ~92 min of trace).
  const bootstrapMs = currentSimUtcDate().getTime()
  for (const sat of satellites) {
    const meanMotion = sat.satrec.no * (1440 / (2 * Math.PI))
    const periodMinutes = meanMotion > 0 ? Math.min(180, 1440 / meanMotion) : 100
    const orbitPositions = buildOrbitPolyline(sat.satrec, bootstrapMs, periodMinutes)

    const orbit = viewer.entities.add({
      id: `${sat.id}__orbit`,
      polyline: {
        positions: orbitPositions,
        width: 1.4,
        material: new Cesium.PolylineDashMaterialProperty({
          color: Cesium.Color.DARKBLUE.withAlpha(0.7),
          dashLength: 12
        }),
        arcType: Cesium.ArcType.NONE
      }
    })
    orbitEntities.set(sat.id, orbit)

    const entity = viewer.entities.add({
      id: sat.id,
      position: orbitPositions[0] ?? Cesium.Cartesian3.fromDegrees(0, 0, 500000),
      point: {
        pixelSize: 10,
        color: Cesium.Color.CYAN,
        outlineColor: Cesium.Color.WHITE,
        outlineWidth: 1.5,
        disableDepthTestDistance: Number.POSITIVE_INFINITY
      },
      label: {
        text: sat.name,
        font: '11px monospace',
        fillColor: Cesium.Color.WHITE,
        outlineColor: Cesium.Color.BLACK,
        outlineWidth: 3,
        style: Cesium.LabelStyle.FILL_AND_OUTLINE,
        pixelOffset: new Cesium.Cartesian2(12, 0),
        showBackground: true,
        backgroundColor: Cesium.Color.fromCssColorString('rgba(15, 21, 32, 0.85)'),
        backgroundPadding: new Cesium.Cartesian2(6, 3),
        disableDepthTestDistance: Number.POSITIVE_INFINITY
      }
    })
    satEntities.set(sat.id, entity)
  }

  updateSatellites()

  // Zoom out enough to see the orbit trace, not just the satellite.
  viewer.camera.flyTo({
    destination: Cesium.Cartesian3.fromDegrees(11.0, 49.5, 20_000_000),
    duration: 0
  })

  // 500 ms is smooth enough for LEO ground tracks (a 7.6 km/s satellite
  // moves ~4 km per tick, well below one pixel at typical zoom levels).
  tickerId = window.setInterval(updateSatellites, 500)
  status.value = 'ready'
}

onMounted(initViewer)
onBeforeUnmount(() => {
  if (tickerId) window.clearInterval(tickerId)
  tickerId = null
  if (resizeObserver) {
    resizeObserver.disconnect()
    resizeObserver = null
  }
  if (viewer) {
    viewer.destroy()
    viewer = null
  }
  satEntities.clear()
  orbitEntities.clear()
  satellites = []
})

// External resize trigger (fires when the parent tab switches to this pane).
// Cesium's Viewer.resize() re-lays the canvas immediately.
defineExpose({
  resize() {
    if (viewer) viewer.resize()
  }
})

const simTimeLabel = computed(() => {
  const s = currentSimTime.value
  if (s == null) return '—'
  const mins = Math.floor(s / 60)
  const secs = Math.floor(s % 60)
  return `${mins}m ${secs}s`
})

const utcLabel = computed(() => {
  const iso = currentUtc.value
  if (!iso) return '—'
  return iso.replace('T', ' ').replace(/\.\d+Z$/, ' UTC')
})
</script>

<template>
  <div class="sat-globe">
    <div ref="globeRoot" class="sat-globe__canvas" />
    <div v-if="status === 'ready'" class="sat-globe__hud">
      <div class="hud-row"><span class="hud-key">Sats</span><span class="hud-val">{{ satCount }}</span></div>
      <div class="hud-row"><span class="hud-key">SimTime</span><span class="hud-val">{{ simTimeLabel }}</span></div>
      <div class="hud-row"><span class="hud-key">UTC</span><span class="hud-val">{{ utcLabel }}</span></div>
    </div>
    <div v-if="status === 'loading'" class="sat-globe__hint">Loading globe…</div>
    <div v-if="status === 'no-endpoint'" class="sat-globe__hint sat-globe__hint--error">
      Backend endpoint /api/satellites not found · restart uvicorn to pick it up
    </div>
    <div v-if="status === 'fetch-error'" class="sat-globe__hint sat-globe__hint--error">
      Could not reach /api/satellites · is dashboard_server running?
    </div>
    <div v-if="status === 'no-satellites'" class="sat-globe__hint">
      No satellites in the space_veins scenario TLE file
    </div>
    <div v-if="status === 'ready' && !running" class="sat-globe__hint sat-globe__hint--soft">
      Idle · showing satellite positions at scenario start time
    </div>
  </div>
</template>

<style scoped>
.sat-globe {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 300px;
  border-radius: 10px;
  overflow: hidden;
  border: 2px solid #444;
  box-shadow: 0 4px 0 #2c3e50, 0 8px 16px rgba(0, 0, 0, 0.18);
  background: #0a0f18;
}

.sat-globe__canvas {
  position: absolute;
  inset: 0;
  z-index: 1;
}

.sat-globe__hud {
  position: absolute;
  top: 10px;
  right: 10px;
  z-index: 2;
  padding: 8px 10px;
  background: rgba(15, 21, 32, 0.85);
  border: 1px solid #3a4452;
  border-radius: 6px;
  color: #cfd9e6;
  font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
  font-size: 11px;
  display: grid;
  grid-template-columns: auto auto;
  gap: 2px 12px;
  pointer-events: none;
}

.hud-key {
  color: #9aa7b8;
}

.hud-val {
  color: hsl(199, 88%, 66%);
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.sat-globe__hint {
  position: absolute;
  bottom: 12px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 2;
  padding: 5px 12px;
  background: rgba(15, 21, 32, 0.85);
  border: 1px solid #3a4452;
  border-radius: 999px;
  color: #cfd9e6;
  font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
  font-size: 12px;
  pointer-events: none;
}

.sat-globe__hint--soft {
  color: #9aa7b8;
}

.sat-globe__hint--error {
  color: #ff9c9c;
  border-color: #a04040;
  background: rgba(60, 15, 15, 0.85);
}
</style>
