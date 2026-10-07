<script setup>
import { nextTick, ref, watch } from 'vue'
import { Card as ACard } from 'ant-design-vue'

const props = defineProps({
  logs: {
    type: Array,
    required: true
  },
  bare: {
    type: Boolean,
    default: false
  }
})

const bodyRef = ref(null)

watch(
  () => props.logs.length,
  async () => {
    await nextTick()
    if (bodyRef.value) {
      bodyRef.value.scrollTop = bodyRef.value.scrollHeight
    }
  }
)

function levelClass(level) {
  return `log-line--${level.toLowerCase()}`
}
</script>

<template>
  <div v-if="bare" ref="bodyRef" class="terminal__body terminal__body--bare">
    <div
      v-for="(log, idx) in logs"
      :key="idx"
      class="log-line"
      :class="levelClass(log.level)"
    >
      <span class="log-line__level">{{ log.level }}:</span>
      <span class="log-line__text">{{ log.text }}</span>
    </div>
  </div>

  <ACard
    v-else
    :bordered="false"
    class="terminal"
    aria-label="Terminal output"
    :body-style="{
      padding: 0,
      flex: 1,
      minHeight: 0,
      overflow: 'hidden',
      display: 'flex',
      flexDirection: 'column'
    }"
  >
    <template #title>
      <span class="terminal__title">Terminal</span>
    </template>

    <div ref="bodyRef" class="terminal__body">
      <div
        v-for="(log, idx) in logs"
        :key="idx"
        class="log-line"
        :class="levelClass(log.level)"
      >
        <span class="log-line__level">{{ log.level }}:</span>
        <span class="log-line__text">{{ log.text }}</span>
      </div>
    </div>
  </ACard>
</template>

<style scoped>
.terminal {
  background: var(--terminal-bg) !important;
  color: var(--terminal-text);
  border: 2px solid #2a2a2a !important;
  border-radius: 8px !important;
  font-family: 'Menlo', 'Monaco', 'Consolas', 'Courier New', monospace;
  font-size: 13px;
  line-height: 1.45;
  box-shadow: 0 4px 0 #1a1a1a, 0 8px 16px rgba(0, 0, 0, 0.18);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-height: 150px;
  max-height: 180px;
}

.terminal :deep(.ant-card-head) {
  background: linear-gradient(180deg, #2a3340 0%, #1a2230 100%);
  border-bottom: 1px solid #444;
  min-height: 0;
  padding: 8px 14px;
  flex-shrink: 0;
}

.terminal :deep(.ant-card-head-wrapper) {
  min-height: 0;
}

.terminal :deep(.ant-card-head-title) {
  padding: 0;
}

.terminal__title {
  color: #cfd9e6;
  font-size: 16px;
  font-weight: 600;
  letter-spacing: 0.4px;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}

.terminal__body {
  padding: 8px 14px;
  overflow-y: auto;
  flex: 1;
  min-height: 0;
}

.terminal__body--bare {
  height: 100%;
  min-height: 150px;
  max-height: 220px;
  background: var(--terminal-bg);
  color: var(--terminal-text);
  font-family: 'Menlo', 'Monaco', 'Consolas', 'Courier New', monospace;
  font-size: 13px;
  line-height: 1.45;
  border-radius: 6px;
}

.terminal__body::-webkit-scrollbar {
  width: 8px;
}
.terminal__body::-webkit-scrollbar-thumb {
  background: #444;
  border-radius: 4px;
  background: hsl(199, 88%, 66%);
}

.log-line {
  white-space: pre-wrap;
  word-break: break-word;
}

.log-line__level {
  margin-right: 6px;
}

.log-line--debug .log-line__level {
  color: #9ec5ff;
}

.log-line--info .log-line__level {
  color: #b8e0a8;
}

.log-line--warn .log-line__level,
.log-line--warning .log-line__level {
  color: #f5c84a;
}

.log-line--error .log-line__level {
  color: #ff7a7a;
}
</style>
