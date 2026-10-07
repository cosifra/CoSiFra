<script setup>
import { computed } from 'vue'
import { Card as ACard, Tooltip as ATooltip } from 'ant-design-vue'
import Sparkline from './Sparkline.vue'

const ACardGrid = ACard.Grid

const props = defineProps({
  simulator: {
    type: Object,
    required: true
  },
  selected: {
    type: Boolean,
    default: false
  },
  locked: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['select', 'toggle-status'])

const toggleLocked = computed(() => props.simulator.locked || props.locked)

const statusTooltip = computed(() => {
  const enabled = props.simulator.status === 'online'
  const state = enabled ? 'enabled' : 'disabled'
  if (props.simulator.locked) return `Module ${props.simulator.name} is always enabled`
  if (props.locked) return `Module ${props.simulator.name} is ${state} (locked while simulation is running)`
  return `Module ${props.simulator.name} is ${state} - click to ${enabled ? 'disable' : 'enable'}`
})

function handleClick() {
  emit('select', props.simulator.id)
}

function handleStatusToggle() {
  if (toggleLocked.value) return
  emit('toggle-status', props.simulator.id)
}

function handleKeydown(event) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    handleClick()
  }
}

const metricKeys = ['cpu', 'mem', 'net']

function formatMetric(key) {
  const metric = props.simulator[key]
  if (props.simulator.status !== 'online') return '-'
  if (key === 'cpu') return `${metric.value.toFixed(1)}%`
  if (key === 'mem') return `${metric.usedMb.toFixed(0)}MB`
  if (metric.kbps >= 1024) return `${(metric.kbps / 1024).toFixed(1)}MB/s`
  return `${metric.kbps.toFixed(1)}KB/s`
}

function metricTooltip(key) {
  const metric = props.simulator[key]
  if (props.simulator.status !== 'online') return `${key.toUpperCase()}: federate disabled`
  if (key === 'cpu') return `CPU usage: ${metric.value.toFixed(1)}%`
  if (key === 'mem') return `Memory usage: ${metric.usedMb.toFixed(1)} MB (${metric.value.toFixed(1)}% of limit)`
  return `Network I/O: ${metric.kbps.toFixed(1)} KB/s`
}
</script>

<template>
  <ACard
    :bordered="false"
    class="sim-card"
    :class="{ 'sim-card--selected': selected }"
    :body-style="{
      padding: '16px 10px 10px',
      flex: '1',
      display: 'flex',
      flexDirection: 'column',
      minHeight: '0'
    }"
    role="button"
    tabindex="0"
    :aria-pressed="selected"
    @click="handleClick"
    @keydown="handleKeydown"
  >
    <template #title>
      <div class="sim-card__head">
        <ATooltip :title="statusTooltip">
          <button
            type="button"
            class="status-dot"
            :class="[`status-dot--${simulator.status}`, { 'status-dot--locked': toggleLocked }]"
            :disabled="toggleLocked"
            :aria-label="statusTooltip"
            @click.stop="handleStatusToggle"
          />
        </ATooltip>
        <span class="sim-card__title">{{ simulator.name }}</span>
        <img
          v-if="simulator.logo"
          :src="simulator.logo"
          :alt="`${simulator.name} logo`"
          class="sim-card__icon"
          :class="{ 'sim-card__icon--simu5g': simulator.logo.includes('simu5g.png') }"
        />
      </div>
    </template>

    <div class="metrics">
      <div
        class="metrics__accent"
        aria-hidden="true"
        :style="{ background: simulator.accent }"
      ></div>
      <div class="metrics__group">
        <ATooltip v-for="key in metricKeys" :key="key" :title="metricTooltip(key)">
          <ACardGrid :hoverable="true" class="metric">
            <span class="metric__label">{{ key.toUpperCase() }}</span>
            <Sparkline :data="simulator[key].history" :width="50" :height="18" />
            <span class="metric__value">{{ formatMetric(key) }}</span>
          </ACardGrid>
        </ATooltip>
      </div>
    </div>
  </ACard>
</template>

<style scoped>
.sim-card {
  background: linear-gradient(180deg, var(--card-bg-2) 0%, var(--card-bg) 100%) !important;
  border: 2px solid var(--card-border) !important;
  border-radius: var(--card-radius) !important;
  box-shadow: var(--card-shadow);
  cursor: pointer;
  transition: transform 0.12s ease, box-shadow 0.12s ease;
  outline: none;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.sim-card:hover {
  transform: translateY(-1px);
}

.sim-card:focus-visible {
  box-shadow: 0 0 0 3px rgba(245, 200, 74, 0.6),
    0 4px 0 var(--card-border),
    0 8px 16px rgba(0, 0, 0, 0.18);
}

.sim-card--selected {
  border-color: var(--highlight) !important;
  box-shadow: 0 0 0 3px rgba(245, 200, 74, 0.45),
    0 4px 0 var(--card-border),
    0 8px 16px rgba(0, 0, 0, 0.18);
}

.sim-card :deep(.ant-card-head) {
  border-bottom: none;
  padding: 6px 10px 0;
  min-height: 0;
  background: transparent;
}

.sim-card :deep(.ant-card-head-wrapper) {
  min-height: 0;
}

.sim-card :deep(.ant-card-head-title) {
  padding: 0;
}

.sim-card__head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.sim-card__title {
  flex: 1;
  font-size: 15px;
  font-weight: 900;
  color: #1f3b54;
  letter-spacing: 0.2px;
  line-height: 1.1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.sim-card__icon {
  flex-shrink: 0;
  height: 50px;
  width: auto;
  max-width: 56px;
  object-fit: contain;
  display: block;
}

.sim-card__icon--simu5g {
  max-width: 100px;
}

.status-dot {
  width: 20px;
  height: 20px;
  padding: 0;
  border-radius: 50%;
  background: var(--status-online);
  border: 2px solid #2c8a3a;
  box-shadow: 0 0 6px rgba(76, 217, 100, 0.6);
  flex-shrink: 0;
  cursor: pointer;
  transition: background-color 0.18s ease, border-color 0.18s ease,
    box-shadow 0.18s ease, transform 0.05s ease;
  outline: none;
}

.status-dot:hover {
  filter: brightness(1.1);
}

.status-dot:active {
  transform: scale(0.92);
}

.status-dot:focus-visible {
  box-shadow: 0 0 0 3px rgba(245, 200, 74, 0.7),
    0 0 6px rgba(76, 217, 100, 0.6);
}

.status-dot--offline {
  background: var(--status-offline);
  border-color: #a02020;
  box-shadow: 0 0 6px rgba(255, 59, 48, 0.6);
}

.status-dot--locked {
  cursor: default;
}

.status-dot--locked:hover {
  filter: none;
}

.status-dot:disabled {
  cursor: default;
}

.metrics {
  display: flex;
  align-items: stretch;
  gap: 8px;
  min-height: 50px;
}

.metrics__accent {
  width: 30px;
  flex-shrink: 0;
  align-self: stretch;
  background: var(--highlight);
  border: 1px solid rgba(0, 0, 0, 0.18);
  border-radius: 4px;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.15);
}

.metrics__group {
  margin-left: auto;
  display: flex;
  gap: 6px;
  align-items: stretch;
}

.metrics :deep(.ant-card-grid) {
  width: 60px !important;
  float: none !important;
  padding: 3px 6px 2px !important;
  background: var(--metric-bg) !important;
  border: 1px solid #5fa9c8 !important;
  border-radius: 6px !important;
  box-shadow: none !important;
  transition: box-shadow 0.18s ease, transform 0.05s ease !important;
  display: flex !important;
  flex-direction: column;
  justify-content: center;
  gap: 2px;
  min-height: 0;
}

.metrics :deep(.ant-card-grid-hoverable:hover) {
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.18) !important;
  transform: translateY(-1px);
  z-index: 1;
}

.metric__label {
  font-size: 10px;
  font-weight: 700;
  color: var(--metric-text);
  letter-spacing: 0.6px;
  line-height: 1.1;
}

.metric__value {
  font-size: 9px;
  font-weight: 600;
  color: var(--metric-text);
  opacity: 0.85;
  line-height: 1;
  white-space: nowrap;
}
</style>
