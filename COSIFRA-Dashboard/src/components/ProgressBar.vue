<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { Button as AButton, Progress as AProgress, Tooltip as ATooltip } from 'ant-design-vue'
import {
  FolderOpenOutlined,
  StopOutlined,
  CaretRightOutlined
} from '@ant-design/icons-vue'
import { useSimulationStore } from '@/stores/simulation'

const store = useSimulationStore()

const now = ref(new Date())
let timer

onMounted(() => {
  timer = setInterval(() => {
    now.value = new Date()
  }, 1000)
})

onUnmounted(() => {
  clearInterval(timer)
})

const clock = computed(() => {
  const h = String(now.value.getHours()).padStart(2, '0')
  const m = String(now.value.getMinutes()).padStart(2, '0')
  return `${h}:${m}`
})

const progressPct = computed(() => Math.round(store.progress))

const progressColor = {
  '0%': '#d3ec5a',
  '50%': '#6dbf3a',
  '100%': '#4a8a2a'
}

function handleRunToggle() {
  if (store.running) {
    store.stopSimulation()
  } else {
    store.startSimulation()
  }
}
</script>

<template>
  <a-row class="progress-row">
    <!-- <AButton  class="ctl-btn" aria-label="Open project">
      <template #icon><FolderOpenOutlined /></template>
    </AButton> -->

    <ATooltip :title="store.running ? 'Stop simulation (kills the running process)' : 'Start simulation (runs poetry run ./run_middleware.py)'">
      <AButton
        class="ctl-btn"
        :aria-label="store.running ? 'Stop simulation' : 'Start simulation'"
        :loading="store.starting || store.stopping"
        @click="handleRunToggle"
      >
        <template #icon>
          <StopOutlined v-if="store.running" style="color: #c0392b" />
          <CaretRightOutlined v-else style="color: #2c8a3a" />
        </template>
      </AButton>
    </ATooltip>

    <div class="progress-wrap">
      <AProgress
        :percent="progressPct"
        :stroke-color="progressColor"
        :stroke-width="22"
        :show-info="true"
        :format="(p) => `${p}%`"
      />
    </div>

    <div class="clock">{{ clock }}</div>
  </a-row>
</template>

<style scoped>
.progress-row {
  align-items: center;
  gap: 10px;
  padding: 10px 15px 4px;
}

.ctl-btn {
  height: 30px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border:1px solid #9d9b9b;
  width: 50px;
}

.progress-wrap {
  flex: 1;
  display: flex;
  align-items: center;
}

.progress-wrap :deep(.ant-progress) {
  width: 100%;
  margin: 0;
}

.progress-wrap :deep(.ant-progress-inner) {
  background: #d2d6d9;
  border: 1px solid #6e7c86;
  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.15);
}

.progress-wrap :deep(.ant-progress-text) {
  font-weight: 700;
  color: #1d2733;
  font-size: 13px;
}

.clock {
  min-width: 70px;
  height: 30px;
  border: 0.5px solid #6e7c86;
  border-radius: 4px;
  background: white;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-variant-numeric: tabular-nums;
  font-size: 15px;
  color: #1d2733;
  font-weight: 500;
}
</style>
