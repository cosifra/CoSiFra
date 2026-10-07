<script setup>
import { computed } from 'vue'

const props = defineProps({
  data: {
    type: Array,
    required: true
  },
  stroke: {
    type: String,
    default: '#f5c84a'
  },
  width: {
    type: Number,
    default: 70
  },
  height: {
    type: Number,
    default: 20
  }
})

const points = computed(() => {
  if (!props.data.length) return ''
  const max = 100
  const min = 0
  const stepX = props.width / Math.max(props.data.length - 1, 1)
  return props.data
    .map((v, i) => {
      const x = i * stepX
      const y = props.height - ((v - min) / (max - min)) * props.height
      return `${x.toFixed(1)},${y.toFixed(1)}`
    })
    .join(' ')
})
</script>

<template>
  <svg
    class="sparkline"
    :viewBox="`0 0 ${width} ${height}`"
    :width="width"
    :height="height"
    preserveAspectRatio="none"
  >
    <polyline
      :points="points"
      fill="none"
      :stroke="stroke"
      stroke-width="1.6"
      stroke-linejoin="round"
      stroke-linecap="round"
    />
  </svg>
</template>

<style scoped>
.sparkline {
  display: block;
}
</style>
