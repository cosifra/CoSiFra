<script setup>
import { onMounted, onUnmounted } from 'vue'
import { storeToRefs } from 'pinia'
import { Row as ARow, Col as ACol } from 'ant-design-vue'
import { useSimulationStore } from '@/stores/simulation'
import Navbar from '@/components/Navbar.vue'
import ProgressBar from '@/components/ProgressBar.vue'
import SimulatorCard from '@/components/SimulatorCard.vue'
import EntitiesPanel from '@/components/EntitiesPanel.vue'
import MapPanel from '@/components/MapPanel.vue'
import FooterPanel from '@/components/FooterPanel.vue'

const store = useSimulationStore()
const {
  simulators,
  entities,
  entityDetails,
  logs,
  selectedSimulator,
  liveVehicles,
  liveUavs,
  running,
  metricsHistory,
  simMetricsHistory
} = storeToRefs(store)

let metricsTimer
let idleTick = 0
const IDLE_METRICS_EVERY_N_TICKS = 5 // containers stay up between runs, so 5s is enough for an idle health check

onMounted(() => {
  metricsTimer = setInterval(() => {
    if (running.value) {
      idleTick = 0
      store.fetchMetrics()
      store.sampleSimMetrics()
      return
    }
    idleTick = (idleTick + 1) % IDLE_METRICS_EVERY_N_TICKS
    if (idleTick === 0) store.fetchMetrics()
  }, 1000)
  store.loadFederates()
  store.syncSimulationStatus()
  store.fetchEntities()
})

onUnmounted(() => {
  clearInterval(metricsTimer)
  store.disconnectLogStream()
  store.disconnectEntityStream()
})
</script>

<template>
  <div class="dashboard">
    <Navbar />
    <ProgressBar />

    <a-row :gutter="16" :wrap="false" class="dashboard__row">
      <a-col :span="14" class="dashboard__col dashboard__col--cards">
        <section class="dashboard__cards" aria-label="Federates">
          <SimulatorCard
            v-for="sim in simulators"
            :key="sim.id"
            :simulator="sim"
            :selected="sim.id === selectedSimulator"
            :locked="store.running"
            @select="store.selectSimulator"
            @toggle-status="store.toggleStatus"
          />
        </section>
      </a-col>

      <a-col :span="10" class="dashboard__col dashboard__col--right">
        <EntitiesPanel :entities="entities" :details="entityDetails" />
        <MapPanel :vehicles="liveVehicles" :uavs="liveUavs" :running="running" />
      </a-col>
    </a-row>

    <footer class="dashboard__footer">
      <FooterPanel
        :logs="logs"
        :metrics-history="metricsHistory"
        :sim-metrics-history="simMetricsHistory"
      />
    </footer>
  </div>
</template>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  /* height: 100vh; */
  width: 100%;
  overflow: hidden;
  background: #ffffff;
}

.dashboard__row {
  flex: 1;
  min-height: 0;
  margin: 0 !important;
  padding: 10px 5px 4px;
}

.dashboard__col {
  display: flex !important;
  flex-direction: column;
  min-height: 0;
}

.dashboard__col--cards > * {
  flex: 1;
  min-height: 0;
}

.dashboard__col--right {
  gap: 12px;
}

.dashboard__col--right > :nth-child(1) {
  flex: 0 0 auto;
}

.dashboard__col--right > :nth-child(2) {
  flex: 1 1 auto;
  min-height: 300px;
}

.dashboard__cards {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  grid-auto-rows: 1fr;
  gap: 30px;
}

.dashboard__footer {
  flex-shrink: 0;
  padding: 8px 15px 10px;
}

@media (max-width: 980px) {
  .dashboard {
    height: auto;
    min-height: 100vh;
    overflow: auto;
  }
  .dashboard__row {
    flex-wrap: wrap !important;
  }
  .dashboard__col:nth-child(1),
  .dashboard__col:nth-child(2) {
    flex: 1 1 100% !important;
    max-width: 100% !important;
  }
  .dashboard__cards {
    grid-template-columns: 1fr;
  }
  .dashboard__col--right > :nth-child(2) {
    min-height: 400px;
  }
}
</style>
