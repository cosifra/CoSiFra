<script setup>
import { onMounted, onUnmounted, ref, computed } from 'vue'
import { storeToRefs } from 'pinia'
import { message as antMessage, Modal } from 'ant-design-vue'
import { UploadOutlined } from '@ant-design/icons-vue'
import { useSimulationStore } from '@/stores/simulation'
import Navbar from '@/components/Navbar.vue'

const store = useSimulationStore()
const { running } = storeToRefs(store)

const scenarios = ref([])
const activeSlug = ref(null)
const loadingList = ref(false)
const uploading = ref(false)
const activatingSlug = ref(null)
const selectedSlug = ref(null)
const openHistorySlug = ref(null)
const historyBySlug = ref({})
const restoringKey = ref(null)

const runs = ref([])
let runsTimer = null

const RUN_STATUS_LABEL = {
  running: 'Running',
  finished: 'Finished',
  stopped: 'Stopped',
  failed: 'Failed'
}

async function loadRuns() {
  try {
    const res = await fetch('/api/simulation/runs')
    if (!res.ok) return
    runs.value = await res.json()
  } catch {}
}

function formatDuration(run) {
  if (!run.started_at) return '—'
  const start = new Date(run.started_at).getTime()
  const end = run.ended_at ? new Date(run.ended_at).getTime() : Date.now()
  const totalSeconds = Math.max(0, Math.round((end - start) / 1000))
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  return `${minutes}m ${seconds}s`
}

function formatDateTime(value) {
  const date = new Date(value)
  const day = String(date.getDate()).padStart(2, '0')
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const year = date.getFullYear()
  const time = date.toLocaleTimeString()
  return `${day}/${month}/${year} ${time}`
}

const country = ref('')
const city = ref('')
const netFile = ref(null)
const polyFile = ref(null)
const rouFile = ref(null)
const cfgFile = ref(null)

const selectedScenario = computed(() => scenarios.value.find((s) => s.slug === selectedSlug.value) || null)

async function loadScenarios() {
  loadingList.value = true
  try {
    const [listRes, activeRes] = await Promise.all([
      fetch('/api/scenarios'),
      fetch('/api/scenarios/active')
    ])
    if (listRes.ok) {
      scenarios.value = await listRes.json()
      if (!selectedSlug.value && scenarios.value.length) {
        const active = scenarios.value.find((s) => s.active)
        selectedSlug.value = active ? active.slug : scenarios.value[0].slug
      }
    }
    if (activeRes.ok) {
      const data = await activeRes.json()
      activeSlug.value = data.slug
    }
  } catch (err) {
    antMessage.error(`Failed to load scenarios: ${err.message}`)
  } finally {
    loadingList.value = false
  }
}

function beforeUploadNet(file) {
  netFile.value = file
  return false
}
function beforeUploadPoly(file) {
  polyFile.value = file
  return false
}
function beforeUploadRou(file) {
  rouFile.value = file
  return false
}
function beforeUploadCfg(file) {
  cfgFile.value = file
  return false
}

function resetForm() {
  country.value = ''
  city.value = ''
  netFile.value = null
  polyFile.value = null
  rouFile.value = null
  cfgFile.value = null
}

const canSubmit = computed(
  () => country.value.trim() && city.value.trim() && netFile.value && polyFile.value && rouFile.value && cfgFile.value
)

async function submitUpload() {
  if (!canSubmit.value || uploading.value) return
  uploading.value = true
  try {
    const form = new FormData()
    form.append('country', country.value.trim())
    form.append('city', city.value.trim())
    form.append('net_file', netFile.value)
    form.append('poly_file', polyFile.value)
    form.append('rou_file', rouFile.value)
    form.append('sumo_cfg_file', cfgFile.value)

    const res = await fetch('/api/scenarios', { method: 'POST', body: form })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `Server responded with ${res.status}`)

    antMessage.success(`Scenario '${data.country} / ${data.city}' saved to the library.`)
    selectedSlug.value = data.slug
    resetForm()
    await loadScenarios()
  } catch (err) {
    antMessage.error(`Upload rejected: ${err.message}`)
  } finally {
    uploading.value = false
  }
}

function confirmActivate(slug) {
  const scenario = scenarios.value.find((s) => s.slug === slug)
  const label = scenario ? `${scenario.city}, ${scenario.country}` : slug
  Modal.confirm({
    title: `Activate '${label}'?`,
    content:
      'This overwrites the road network, routes and points-of-interest that SUMO, space_veins and Simu5G currently load. The previous scenario stays in the library and can be reactivated any time.',
    okText: 'Activate',
    onOk: () => activate(slug)
  })
}

async function activate(slug) {
  if (running.value) {
    antMessage.error('Stop the simulation before activating a different scenario.')
    return
  }
  activatingSlug.value = slug
  try {
    const res = await fetch(`/api/scenarios/${encodeURIComponent(slug)}/activate`, { method: 'POST' })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `Server responded with ${res.status}`)
    antMessage.success(`Scenario '${slug}' is now active.`)
    await Promise.all([loadScenarios(), store.loadActiveScenario()])
  } catch (err) {
    antMessage.error(`Activation failed: ${err.message}`)
  } finally {
    activatingSlug.value = null
  }
}

async function toggleHistory(slug) {
  if (openHistorySlug.value === slug) {
    openHistorySlug.value = null
    return
  }
  openHistorySlug.value = slug
  if (historyBySlug.value[slug]) return
  try {
    const res = await fetch(`/api/scenarios/${encodeURIComponent(slug)}/history`)
    if (!res.ok) return
    const data = await res.json()
    historyBySlug.value = { ...historyBySlug.value, [slug]: data.history }
  } catch (err) {
    antMessage.error(`Failed to load history: ${err.message}`)
  }
}

function confirmRestore(slug, timestamp) {
  Modal.confirm({
    title: `Restore version ${timestamp}?`,
    content: `The current library files for '${slug}' will be archived and replaced by this earlier upload. Activate the scenario afterwards to push it live.`,
    okText: 'Restore',
    onOk: () => restore(slug, timestamp)
  })
}

async function restore(slug, timestamp) {
  restoringKey.value = `${slug}/${timestamp}`
  try {
    const res = await fetch(`/api/scenarios/${encodeURIComponent(slug)}/history/${encodeURIComponent(timestamp)}/restore`, {
      method: 'POST'
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new Error(data.detail || `Server responded with ${res.status}`)
    antMessage.success(`Restored '${slug}' to version ${timestamp}.`)
    delete historyBySlug.value[slug]
    await loadScenarios()
  } catch (err) {
    antMessage.error(`Restore failed: ${err.message}`)
  } finally {
    restoringKey.value = null
  }
}

function confirmRunHistoryVersion(slug, timestamp) {
  if (running.value) {
    antMessage.error('Stop the simulation before switching to a different scenario version.')
    return
  }
  Modal.confirm({
    title: `Run version ${timestamp}?`,
    content:
      'Restores this earlier upload as the current version for this scenario and immediately activates it, so the next Start on the Dashboard uses it. The version it replaces is archived, not deleted.',
    okText: 'Restore & activate',
    onOk: () => runHistoryVersion(slug, timestamp)
  })
}

async function runHistoryVersion(slug, timestamp) {
  restoringKey.value = `${slug}/${timestamp}`
  try {
    const restoreRes = await fetch(
      `/api/scenarios/${encodeURIComponent(slug)}/history/${encodeURIComponent(timestamp)}/restore`,
      { method: 'POST' }
    )
    const restoreData = await restoreRes.json().catch(() => ({}))
    if (!restoreRes.ok) throw new Error(restoreData.detail || `Server responded with ${restoreRes.status}`)

    const activateRes = await fetch(`/api/scenarios/${encodeURIComponent(slug)}/activate`, { method: 'POST' })
    const activateData = await activateRes.json().catch(() => ({}))
    if (!activateRes.ok) throw new Error(activateData.detail || `Server responded with ${activateRes.status}`)

    antMessage.success(`'${slug}' restored to version ${timestamp} and activated.`)
    delete historyBySlug.value[slug]
    await Promise.all([loadScenarios(), store.loadActiveScenario()])
  } catch (err) {
    antMessage.error(`Failed to run this version: ${err.message}`)
  } finally {
    restoringKey.value = null
  }
}

onMounted(() => {
  loadScenarios()
  loadRuns()
  runsTimer = setInterval(loadRuns, 4000)
})

onUnmounted(() => {
  if (runsTimer) clearInterval(runsTimer)
})
</script>

<template>
  <div class="manager">
    <Navbar />

    <div class="manager__body">
      <a-alert
        v-if="running"
        type="warning"
        show-icon
        message="A simulation is running"
        description="Scenario activation is disabled until it is stopped, so the currently running federates never have their map files swapped out from under them."
        class="manager__banner"
      />

      <div class="manager__grid">
        <a-card title="Upload a scenario" class="manager__card" :bordered="false">
          <p class="manager__hint">
            Upload the related files to create a new scenario.
          </p>

          <a-form layout="vertical">
            <div class="manager__form-row">
              <a-form-item label="Country" required>
                <a-input v-model:value="country" placeholder="e.g. Germany" />
              </a-form-item>
              <a-form-item label="City" required>
                <a-input v-model:value="city" placeholder="e.g. Erlangen" />
              </a-form-item>
            </div>

            <div class="manager__form-row">
              <a-form-item label="Network file (.net.xml)" required>
                <a-upload :max-count="1" :before-upload="beforeUploadNet" :show-upload-list="false">
                  <a-button block><UploadOutlined /> {{ netFile ? netFile.name : 'Choose .net.xml' }}</a-button>
                </a-upload>
              </a-form-item>

              <a-form-item label="Polygons / POIs file (.poly.xml)" required>
                <a-upload :max-count="1" :before-upload="beforeUploadPoly" :show-upload-list="false">
                  <a-button block><UploadOutlined /> {{ polyFile ? polyFile.name : 'Choose .poly.xml' }}</a-button>
                </a-upload>
              </a-form-item>
            </div>

            <div class="manager__form-row">
              <a-form-item label="Routes file (.rou.xml)" required>
                <a-upload :max-count="1" :before-upload="beforeUploadRou" :show-upload-list="false">
                  <a-button block><UploadOutlined /> {{ rouFile ? rouFile.name : 'Choose .rou.xml' }}</a-button>
                </a-upload>
              </a-form-item>

              <a-form-item label="SUMO config file (.sumocfg)" required>
                <a-upload :max-count="1" :before-upload="beforeUploadCfg" :show-upload-list="false">
                  <a-button block><UploadOutlined /> {{ cfgFile ? cfgFile.name : 'Choose .sumocfg' }}</a-button>
                </a-upload>
              </a-form-item>
            </div>

            <a-button type="primary" :loading="uploading" :disabled="!canSubmit" @click="submitUpload">
              Save to library
            </a-button>
          </a-form>
        </a-card>

        <a-card title="Scenario library" class="manager__card" :bordered="false">
          <p class="manager__hint">
            Pick and activate an existing scenario to start a new simulation
          </p>

          <a-select
            v-model:value="selectedSlug"
            :loading="loadingList"
            class="manager__select"
            placeholder="Select a scenario"
            :options="scenarios.map((s) => ({ value: s.slug, label: `${s.city}, ${s.country}${s.active ? '  (active)' : ''}` }))"
          />

          <div v-if="selectedScenario" class="manager__selected">
            <div class="manager__selected-row">
              <span class="manager__badge" :class="{ 'manager__badge--active': selectedScenario.active }">
                {{ selectedScenario.active ? 'Active' : 'Not active' }}
              </span>
              <span>{{ selectedScenario.version_count }} version(s)</span>
              <span>Updated {{ formatDateTime(selectedScenario.updated_at) }}</span>
            </div>

            <div class="manager__actions">
              <a-button
                type="primary"
                :disabled="selectedScenario.active || running"
                :loading="activatingSlug === selectedScenario.slug"
                @click="confirmActivate(selectedScenario.slug)"
              >
                Activate
              </a-button>
              <a-button @click="toggleHistory(selectedScenario.slug)">
                {{ openHistorySlug === selectedScenario.slug ? 'Hide history' : 'View history' }}
              </a-button>
            </div>

            <div v-if="openHistorySlug === selectedScenario.slug" class="manager__history">
              <p v-if="!(historyBySlug[selectedScenario.slug] || []).length" class="manager__hint">
                No earlier versions, this is the first upload for this scenario.
              </p>
              <ul v-else>
                <li v-for="ts in historyBySlug[selectedScenario.slug]" :key="ts">
                  <span>{{ ts }}</span>
                  <span class="manager__history-actions">
                    <a-button
                      size="small"
                      type="primary"
                      :disabled="running"
                      :loading="restoringKey === `${selectedScenario.slug}/${ts}`"
                      @click="confirmRunHistoryVersion(selectedScenario.slug, ts)"
                    >
                      Restore &amp; activate
                    </a-button>
                    <a-button
                      size="small"
                      :loading="restoringKey === `${selectedScenario.slug}/${ts}`"
                      @click="confirmRestore(selectedScenario.slug, ts)"
                    >
                      Restore only
                    </a-button>
                  </span>
                </li>
              </ul>
            </div>
          </div>

          <p v-else-if="!loadingList" class="manager__hint">No scenarios uploaded yet.</p>
        </a-card>

        <a-card title="Recent simulation runs" class="manager__card manager__card--wide" :bordered="false">
          <p class="manager__hint">
            Every Simulation from the Dashboard is logged here with whichever scenario was active at the
            time.
          </p>

          <p v-if="!runs.length" class="manager__hint">No simulations have been run yet.</p>
          <ul v-else class="manager__runs">
            <li v-for="run in runs" :key="run.id" class="manager__run">
              <span class="manager__badge" :class="`manager__badge--${run.status}`">
                {{ RUN_STATUS_LABEL[run.status] || run.status }}
              </span>
              <span class="manager__run-scenario">{{ run.scenario_label }}</span>
              <span class="manager__run-time">{{ formatDateTime(run.started_at) }}</span>
              <span class="manager__run-duration">{{ formatDuration(run) }}</span>
              <span v-if="run.exit_code !== null" class="manager__run-exit">exit {{ run.exit_code }}</span>
            </li>
          </ul>
        </a-card>
      </div>
    </div>
  </div>
</template>

<style scoped>
.manager {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
  background: #ffffff;
}

.manager__body {
  padding: 18px 24px 40px;
  max-width: 1100px;
  margin: 0 auto;
  width: 100%;
}

.manager__banner {
  margin-bottom: 16px;
}

.manager__grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
  gap: 20px;
}

.manager__card {
  border: 2px solid var(--card-border);
  border-radius: var(--card-radius);
  box-shadow: var(--card-shadow);
}

.manager__hint {
  font-size: 13px;
  color: #4a5b6b;
  line-height: 1.5;
  margin-bottom: 14px;
}

.manager__form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.manager__select {
  width: 100%;
  margin-bottom: 14px;
}

.manager__selected {
  border-top: 1px solid #e2ecf2;
  padding-top: 12px;
}

.manager__selected-row {
  display: flex;
  gap: 14px;
  align-items: center;
  font-size: 12px;
  color: #4a5b6b;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.manager__badge {
  font-weight: 700;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #e2ecf2;
  color: #4a5b6b;
}

.manager__badge--active,
.manager__badge--finished {
  background: var(--status-online);
  color: #0a3d14;
}

.manager__badge--running {
  background: var(--highlight);
  color: #4a3400;
}

.manager__badge--failed {
  background: var(--status-offline);
  color: #4a0a0a;
}

.manager__badge--stopped {
  background: #e2ecf2;
  color: #4a5b6b;
}

.manager__card--wide {
  grid-column: 1 / -1;
}

.manager__runs {
  list-style: none;
  margin: 0;
  padding: 0 4px 0 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: calc(4 * 44px + 3 * 8px);
  overflow-y: auto;
}

.manager__run {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  flex-shrink: 0;
  box-sizing: border-box;
  min-height: 44px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #f5f9fb;
  font-size: 13px;
  color: #2a3a4a;
}

.manager__run-scenario {
  font-weight: 600;
}

.manager__run-time {
  color: #4a5b6b;
  font-size: 12px;
  margin-left: auto;
}

.manager__run-duration,
.manager__run-exit {
  color: #4a5b6b;
  font-size: 12px;
}

.manager__actions {
  display: flex;
  gap: 10px;
}

.manager__history {
  margin-top: 14px;
  border-top: 1px dashed #e2ecf2;
  padding-top: 12px;
}

.manager__history ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.manager__history li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
  gap: 10px;
  flex-wrap: wrap;
}

.manager__history-actions {
  display: flex;
  gap: 6px;
}
</style>
