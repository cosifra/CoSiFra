import { defineStore } from 'pinia'
import { message as antMessage } from 'ant-design-vue'

import simuLogo from '@/assets/simu5g.png'
import mobisimLogo from '@/assets/mobisim.png'
import sumoLogo from '@/assets/sumo.png'
import spaceveinsLogo from '@/assets/spaceveins.png'
import cosifraLogo from '@/assets/cosfifra.png'
import cosifraFallback from '@/assets/cosifralogo.png'

const SPARK_LEN = 32
// Network throughput has no natural 0-100 ceiling like CPU/mem percent, so the
// sparkline treats this as "100% load" for visualization purposes only.
const NET_SPARK_CAP_KBPS = 512
// Rolling window for the ECharts detail panel. 300 samples at the 1 s /api/metrics
// poll interval keeps five minutes of history without unbounded memory growth.
const HISTORY_LEN = 300

function flatSeries() {
  return Array.from({ length: SPARK_LEN }, () => 0)
}

function pushSample(history, value) {
  history.push(Math.max(0, Math.min(100, value)))
  if (history.length > SPARK_LEN) history.shift()
}

function pushTimeSample(history, t, value) {
  history.push([t, value])
  if (history.length > HISTORY_LEN) history.shift()
}

function buildMetricsHistory() {
  const bucket = {}
  for (const def of SIMULATOR_DEFS) {
    bucket[def.metricsKey] = { cpu: [], mem: [], net: [] }
  }
  return bucket
}

// Bins for the vehicle speed distribution (km/h). Six 10-km/h buckets plus an
// overflow (50+) covers the typical urban SUMO scenario without noise.
export const SPEED_BINS = [
  { label: '0-10', min: 0, max: 10 },
  { label: '10-20', min: 10, max: 20 },
  { label: '20-30', min: 20, max: 30 },
  { label: '30-40', min: 30, max: 40 },
  { label: '40-50', min: 40, max: 50 },
  { label: '50+', min: 50, max: Infinity }
]

function emptySpeedHistogram() {
  return SPEED_BINS.map((b) => ({ bin: b.label, count: 0 }))
}

function buildSimMetricsHistory() {
  return {
    vehicleCount: [],
    avgSpeed: [],
    uavCount: [],
    uavAvgAlt: [],
    rtf: [],
    speedHistogram: emptySpeedHistogram(),
    // uavAltitudes: { [uavId]: { lastSeen: epochMs, series: [[t, alt], ...] } }
    // Entries are pruned when a UAV disappears for more than 30 s so the map
    // does not grow without bound over a long-running simulation.
    uavAltitudes: {}
  }
}

const UAV_TRACK_STALE_MS = 30_000

// Maps a dashboard card to the federate entry it controls in sim_config.json.
// Cards with `federate: null` are locked: they always stay active and cannot
// be toggled from the UI (Application and CoSiFra represent the framework itself).
// `metricsKey` selects which entry of GET /api/metrics feeds this card: the
// docker-backed federates key by federate name, CoSiFra (no federate) keys by
// 'cosifra' (the run_middleware.py master process — see dashboard_server.py).
export const SIMULATOR_DEFS = [
  { id: 'simu', name: 'Simu5G', federate: 'veins_server', metricsKey: 'veins_server', accent: '#f5c84a', logo: simuLogo },
  { id: 'airmobisim', name: 'AirMobiSim', federate: 'airmobisim', metricsKey: 'airmobisim', accent: '#0000ff', logo: mobisimLogo },
  { id: 'sumo', name: 'SUMO', federate: 'sumo', metricsKey: 'sumo', accent: '#7c5cff', logo: sumoLogo },
  { id: 'space_veins', name: 'space_Veins', federate: 'space_veins', metricsKey: 'space_veins', accent: '#D81B60', logo: spaceveinsLogo },
  { id: 'application', name: 'Application', federate: 'application', metricsKey: 'application', accent: '#50f2db', logo: cosifraFallback },
  { id: 'cosifra', name: 'CoSiFra', federate: null, metricsKey: 'cosifra', accent: '#f57b5c', logo: cosifraLogo }
]

function buildSimulators() {
  return SIMULATOR_DEFS.map((def) => ({
    id: def.id,
    name: def.name,
    federate: def.federate,
    metricsKey: def.metricsKey,
    locked: def.federate === null,
    active: true,
    status: 'online',
    accent: def.accent,
    logo: def.logo,
    cpu: { value: 0, history: flatSeries() },
    mem: { value: 0, usedMb: 0, history: flatSeries() },
    net: { value: 0, kbps: 0, history: flatSeries() }
  }))
}

export const useSimulationStore = defineStore('simulation', {
  state: () => ({
    progress: 0,
    running: false,
    starting: false,
    stopping: false,
    selectedSimulator: 'cosifra',
    logSocket: null,
    entitySocket: null,
    simulators: buildSimulators(),
    activeScenario: null,
    entities: [],
    entityDetails: {},
    liveVehicles: [],
    liveUavs: [],
    logs: [],
    metricsHistory: buildMetricsHistory(),
    simMetricsHistory: buildSimMetricsHistory(),
    // Latest SimTime / wall-elapsed snapshot parsed from the middleware progress
    // line. Used to derive the real-time factor (SimTime / Elapsed).
    simProgressSnapshot: { simTime: 0, elapsed: 0, updatedAt: 0 }
  }),
  actions: {
    selectSimulator(id) {
      this.selectedSimulator = id
    },
    async loadFederates() {
      try {
        const res = await fetch('/api/federates')
        if (!res.ok) return
        const federates = await res.json()
        const byName = new Map(federates.map((f) => [f.name, f]))
        this.simulators.forEach((sim) => {
          if (!sim.federate) return
          const federate = byName.get(sim.federate)
          if (!federate) return
          sim.active = federate.active
          sim.status = federate.active ? 'online' : 'offline'
        })
      } catch (err) {
        this.pushLog({ level: 'ERROR', text: `Failed to load federate config: ${err.message}` })
      }
    },
    async loadActiveScenario() {
      try {
        const res = await fetch('/api/scenarios/active')
        if (!res.ok) return
        this.activeScenario = await res.json()
      } catch {}
    },
    async fetchEntities() {
      try {
        const res = await fetch('/api/entities')
        if (!res.ok) return
        const { entities, details } = await res.json()
        this.entities = entities
        this.entityDetails = details
      } catch (err) {
        this.pushLog({ level: 'ERROR', text: `Failed to load entities: ${err.message}` })
      }
    },
    async syncSimulationStatus() {
      try {
        const res = await fetch('/api/simulation/status')
        if (!res.ok) return
        const { running } = await res.json()
        this.running = running
        if (running) {
          this.connectLogStream()
          this.connectEntityStream()
        }
      } catch {
        // Backend unreachable — leave default (not running) state in place.
      }
    },
    async toggleStatus(id) {
      const sim = this.simulators.find((s) => s.id === id)
      if (!sim || sim.locked || this.running) return

      const nextActive = !sim.active
      try {
        const res = await fetch(`/api/federates/${sim.federate}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ active: nextActive })
        })
        if (!res.ok) throw new Error(`Server responded with ${res.status}`)
        sim.active = nextActive
        sim.status = nextActive ? 'online' : 'offline'
        this.pushLog({ level: 'INFO', text: `Module '${sim.name}' ${nextActive ? 'enabled' : 'disabled'}` })
      } catch (err) {
        this.pushLog({ level: 'ERROR', text: `Failed to update '${sim.federate}': ${err.message}` })
        antMessage.error(`Failed to update '${sim.name}'. Please try again.`)
      }
    },
    async startSimulation() {
      if (this.running || this.starting) return
      this.starting = true
      try {
        const res = await fetch('/api/simulation/start', { method: 'POST' })
        if (!res.ok) throw new Error(`Server responded with ${res.status}`)
        this.running = true
        this.progress = 0
        this.connectLogStream()
        this.connectEntityStream()
      } catch (err) {
        this.pushLog({ level: 'ERROR', text: `Failed to start simulation: ${err.message}` })
        antMessage.error('Failed to start the simulation. Please try again.')
      } finally {
        this.starting = false
      }
    },
    async stopSimulation() {
      if (!this.running || this.stopping) return
      this.stopping = true
      try {
        const res = await fetch('/api/simulation/stop', { method: 'POST' })
        if (!res.ok && res.status !== 409) throw new Error(`Server responded with ${res.status}`)
        if (res.status === 409) {
          // Backend already considers it stopped (e.g. it exited on its own just
          // before this call) — no further 'finished'/'status' broadcast will
          // arrive on the log socket, so resync directly.
          this.running = false
          this.progress = 0
          this.disconnectLogStream()
          this.disconnectEntityStream()
        }
        // Otherwise: leave `running` as-is. The backend awaits the process exit
        // before responding, then broadcasts 'finished' (drives the toast) and
        // 'status' (drives disconnect) over the still-open log socket — closing
        // it here instead would race the 'finished' broadcast and drop the toast.
      } catch (err) {
        this.pushLog({ level: 'ERROR', text: `Failed to stop simulation: ${err.message}` })
        antMessage.error('Failed to stop the simulation. Please try again.')
      } finally {
        this.stopping = false
      }
    },
    connectLogStream() {
      if (this.logSocket) return
      const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
      const socket = new WebSocket(`${protocol}://${window.location.host}/ws/logs`)
      socket.onmessage = (event) => {
        let message
        try {
          message = JSON.parse(event.data)
        } catch {
          this.pushLog({ level: 'INFO', text: event.data })
          return
        }
        if (message.type === 'status') {
          this.running = message.running
          if (!message.running) {
            this.disconnectLogStream()
            this.disconnectEntityStream()
          }
        } else if (message.type === 'finished') {
          if (message.user_requested) {
            this.progress = 0
            antMessage.info('Simulation stopped')
          } else if (message.exit_code === 0) {
            this.progress = 100
            antMessage.success('Simulation finished successfully')
          } else {
            antMessage.error(`Simulation exited with an error (code ${message.exit_code}). Please try again.`)
          }
        } else {
          // run_simulation_loop() reports real progress once per second as a
          // "DEBUG: === PROGRESS === SimTime: .. | Elapsed: ..s | NN.NN% complete ==="
          // log line (see MasterScenarioManager.report_simulation_progress) — parse
          // both the percentage and the SimTime/Elapsed pair (the latter feeds the
          // real-time-factor chart in the Simulation metrics tab).
          const progress = message.text?.match(
            /SimTime:\s*([\d.]+).*?Elapsed:\s*([\d.]+)s.*?([\d.]+)%\s*complete/
          )
          if (progress) {
            const simTime = parseFloat(progress[1])
            const elapsed = parseFloat(progress[2])
            const percent = parseFloat(progress[3])
            this.progress = Math.min(100, Math.max(0, percent))
            this.simProgressSnapshot = { simTime, elapsed, updatedAt: Date.now() }
          } else {
            const pctOnly = message.text?.match(/([\d.]+)%\s*complete/)
            if (pctOnly) {
              this.progress = Math.min(100, Math.max(0, parseFloat(pctOnly[1])))
            }
          }
          this.pushLog({ level: message.level, text: message.text })
        }
      }
      socket.onclose = () => {
        if (this.logSocket === socket) this.logSocket = null
      }
      this.logSocket = socket
    },
    disconnectLogStream() {
      if (!this.logSocket) return
      this.logSocket.close()
      this.logSocket = null
    },
    connectEntityStream() {
      if (this.entitySocket) return
      const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
      const socket = new WebSocket(`${protocol}://${window.location.host}/ws/entities`)
      socket.onmessage = (event) => {
        let snapshot
        try {
          snapshot = JSON.parse(event.data)
        } catch {
          return
        }
        this.liveVehicles = snapshot.vehicles ?? []
        this.liveUavs = snapshot.uavs ?? []
      }
      socket.onclose = () => {
        if (this.entitySocket === socket) this.entitySocket = null
      }
      this.entitySocket = socket
    },
    disconnectEntityStream() {
      if (!this.entitySocket) {
        this.liveVehicles = []
        this.liveUavs = []
        return
      }
      this.entitySocket.close()
      this.entitySocket = null
      this.liveVehicles = []
      this.liveUavs = []
    },
    async fetchMetrics() {
      try {
        const res = await fetch('/api/metrics')
        if (!res.ok) return
        const metrics = await res.json()
        const now = Date.now()
        this.simulators.forEach((sim) => {
          const reading = metrics[sim.metricsKey]
          const active = !!reading?.available

          pushSample(sim.cpu.history, active ? reading.cpu_percent : 0)
          sim.cpu.value = active ? reading.cpu_percent : 0

          pushSample(sim.mem.history, active ? reading.mem_percent : 0)
          sim.mem.value = active ? reading.mem_percent : 0
          sim.mem.usedMb = active ? reading.mem_used_mb : 0

          const netLoadPct = active ? (reading.net_kbps / NET_SPARK_CAP_KBPS) * 100 : 0
          pushSample(sim.net.history, netLoadPct)
          sim.net.value = netLoadPct
          sim.net.kbps = active ? reading.net_kbps : 0

          const bucket = this.metricsHistory[sim.metricsKey]
          if (bucket) {
            pushTimeSample(bucket.cpu, now, active ? reading.cpu_percent : 0)
            pushTimeSample(bucket.mem, now, active ? reading.mem_used_mb : 0)
            pushTimeSample(bucket.net, now, active ? reading.net_kbps : 0)
          }
        })
      } catch {
        // Backend unreachable — leave the last known readings in place.
      }
    },
    resetMetricsHistory() {
      this.metricsHistory = buildMetricsHistory()
    },
    resetSimMetricsHistory() {
      this.simMetricsHistory = buildSimMetricsHistory()
      this.simProgressSnapshot = { simTime: 0, elapsed: 0, updatedAt: 0 }
    },
    // Sampled every second from the Dashboard view. Reads the latest entity
    // snapshots (already pushed at 4 Hz by /ws/entities) plus the latest
    // parsed SimTime/Elapsed pair and appends one point to each rolling buffer
    // in simMetricsHistory. Kept lightweight — no allocations beyond the
    // updated arrays — because it fires alongside fetchMetrics().
    sampleSimMetrics() {
      const now = Date.now()
      const h = this.simMetricsHistory
      const vehicles = this.liveVehicles
      const uavs = this.liveUavs

      pushTimeSample(h.vehicleCount, now, vehicles.length)
      pushTimeSample(h.uavCount, now, uavs.length)

      if (vehicles.length > 0) {
        let sumSpeed = 0
        const bins = SPEED_BINS.map(() => 0)
        for (const v of vehicles) {
          const mps = v.speed ?? 0
          sumSpeed += mps
          const kmh = mps * 3.6
          let idx = SPEED_BINS.findIndex((b) => kmh >= b.min && kmh < b.max)
          if (idx === -1) idx = SPEED_BINS.length - 1
          bins[idx]++
        }
        pushTimeSample(h.avgSpeed, now, (sumSpeed / vehicles.length) * 3.6)
        h.speedHistogram = SPEED_BINS.map((b, i) => ({ bin: b.label, count: bins[i] }))
      } else {
        pushTimeSample(h.avgSpeed, now, 0)
        h.speedHistogram = emptySpeedHistogram()
      }

      if (uavs.length > 0) {
        let sumAlt = 0
        for (const u of uavs) {
          const alt = u.alt ?? 0
          sumAlt += alt
          const key = String(u.id)
          let track = h.uavAltitudes[key]
          if (!track) {
            track = { lastSeen: now, series: [] }
            h.uavAltitudes[key] = track
          }
          track.lastSeen = now
          pushTimeSample(track.series, now, alt)
        }
        pushTimeSample(h.uavAvgAlt, now, sumAlt / uavs.length)
      } else {
        pushTimeSample(h.uavAvgAlt, now, 0)
      }
      for (const key of Object.keys(h.uavAltitudes)) {
        if (now - h.uavAltitudes[key].lastSeen > UAV_TRACK_STALE_MS) {
          delete h.uavAltitudes[key]
        }
      }

      const snap = this.simProgressSnapshot
      const rtf = snap.updatedAt > 0 && snap.elapsed > 0 ? snap.simTime / snap.elapsed : 0
      pushTimeSample(h.rtf, now, rtf)
    },
    pushLog(entry) {
      this.logs.push(entry)
      if (this.logs.length > 200) this.logs.shift()
    }
  }
})
