<script setup>
import { computed, ref, watch } from 'vue'
import { Card as ACard, Button as AButton, Modal as AModal, Select as ASelect } from 'ant-design-vue'
import { InfoCircleOutlined } from '@ant-design/icons-vue'

const props = defineProps({
  entities: {
    type: Array,
    required: true
  },
  details: {
    type: Object,
    default: () => ({})
  }
})

const showDetails = ref(false)
const selectedUavIndex = ref(0)
const activeScenario = ref(null)

const uavs = computed(() => props.details.airmobisim?.uavs ?? [])
const selectedUav = computed(() => uavs.value[selectedUavIndex.value] ?? {})
const uavOptions = computed(() => uavs.value.map((_, idx) => ({ value: idx, label: `UAV #${idx + 1}` })))

watch(showDetails, async (open) => {
  if (!open) return
  selectedUavIndex.value = 0
  try {
    const res = await fetch('/api/scenarios/active')
    activeScenario.value = res.ok ? await res.json() : null
  } catch {
    activeScenario.value = null
  }
})
</script>

<template>
  <ACard
    :bordered="false"
    class="entities"
    :body-style="{
      padding: '8px 12px',
      display: 'flex',
      alignItems: 'center',
      flexWrap: 'wrap',
      gap: '8px 14px'
    }"
  >
    <template #title>
      <span class="entities__title">Entities</span>
    </template>

    <template #extra>
      <AButton size="small" class="entities__details-btn" @click="showDetails = true">
        <template #icon><InfoCircleOutlined /></template>
        Details
      </AButton>
    </template>

    <span v-for="(entity, idx) in entities" :key="idx" class="entity-chip">
      <span class="entity-chip__dot" aria-hidden="true" :style="{ background: entity.color }" />
      <span class="entity-chip__label">{{ entity.type }}</span>
      <span class="entity-chip__count">{{ entity.count }}</span>
    </span>

    <AModal
      v-model:open="showDetails"
      title="Entity source data"
      :footer="null"
      width="560px"
      wrap-class-name="entities-details-modal"
    >
      <section class="details-section">
        <h4 class="details-section__title">Vehicle - SUMO</h4>
        <div class="kv-row">
          <span class="kv-row__key">Active scenario</span>
          <span class="kv-row__value">
            {{ activeScenario?.slug ? `${activeScenario.city}, ${activeScenario.country}` : 'None activated' }}
          </span>
        </div>
        <div class="kv-row">
          <span class="kv-row__key">Vehicle count</span>
          <span class="kv-row__value">{{ details.sumo?.vehicleCount ?? '-' }}</span>
        </div>
        <div class="kv-row">
          <span class="kv-row__key">Route file</span>
          <span class="kv-row__value">{{ details.sumo?.routeFile ?? '-' }}</span>
        </div>
        <div class="kv-row">
          <span class="kv-row__key">SUMO config</span>
          <span class="kv-row__value">{{ details.sumo?.configFile ?? '-' }}</span>
        </div>
        <p class="kv-note">
          File names stay fixed as <code>erlangen.*</code> for every scenario — activation always
          deploys the active scenario's files under these generic names, so the name itself
          doesn't change with "Active scenario" above.
        </p>
      </section>

      <section class="details-section">
        <h4 class="details-section__title">Satellite - space_Veins</h4>
        <div class="kv-row">
          <span class="kv-row__key">Satellite count</span>
          <span class="kv-row__value">{{ details.space_veins?.satelliteCount ?? '-' }}</span>
        </div>
        <div class="kv-row">
          <span class="kv-row__key">minElevationAngleV2S</span>
          <span class="kv-row__value">{{ details.space_veins?.minElevationAngleV2S ?? '-' }}</span>
        </div>
        <div
          v-for="(bitrate, i) in details.space_veins?.radioTransmitterBitrate ?? []"
          :key="'br-' + i"
          class="kv-row"
        >
          <span class="kv-row__key">{{ bitrate.target }}</span>
          <span class="kv-row__value">{{ bitrate.value }}</span>
        </div>
      </section>

      <section class="details-section">
        <h4 class="details-section__title">UAV - AirMobiSim</h4>
        <div class="kv-row">
          <span class="kv-row__key">UAV count</span>
          <span class="kv-row__value">{{ details.airmobisim?.uavCount ?? '-' }}</span>
        </div>
        <div class="kv-row">
          <span class="kv-row__key">linearMobility</span>
          <span class="kv-row__value">{{ details.airmobisim?.linearMobility ?? '-' }}</span>
        </div>
        <div class="kv-row">
          <span class="kv-row__key">splineMobility</span>
          <span class="kv-row__value">{{ details.airmobisim?.splineMobility ?? '-' }}</span>
        </div>
        <ASelect
          v-if="uavs.length"
          v-model:value="selectedUavIndex"
          class="uav-select"
          popup-class-name="uav-select-dropdown"
          size="small"
          :options="uavOptions"
        />
        <div v-if="uavs.length" class="details-subsection">
          <div v-for="(value, key) in selectedUav" :key="key" class="kv-row">
            <span class="kv-row__key">{{ key }}</span>
            <span class="kv-row__value">{{ value }}</span>
          </div>
        </div>
      </section>

      <section class="details-section">
        <h4 class="details-section__title">Base station - Simu5G / Veins</h4>
        <div class="kv-row">
          <span class="kv-row__key">Base station count</span>
          <span class="kv-row__value">{{ details.sumo5g?.gnbCount ?? '-' }}</span>
        </div>
        <div
          v-for="(pos, name) in details.sumo5g?.mobility ?? {}"
          :key="name"
          class="kv-row"
        >
          <span class="kv-row__key">{{ name }} position</span>
          <span class="kv-row__value">x={{ pos.x }}, y={{ pos.y }}, z={{ pos.z }}</span>
        </div>
      </section>
    </AModal>
  </ACard>
</template>

<style scoped>
.entities {
  background: var(--entities-bg) !important;
  border-radius: 10px !important;
  border: 2px solid #444 !important;
  display: flex;
  flex-direction: column;
  min-height: 0;
  box-shadow: 0 4px 0 #2c3e50, 0 8px 16px rgba(0, 0, 0, 0.18);
}

.entities :deep(.ant-card-head) {
  background: linear-gradient(180deg, #2a3340 0%, #1a2230 100%);
  border-bottom: 1px solid #444;
  min-height: 0;
  padding: 8px 14px;
  flex-shrink: 0;
}

.entities :deep(.ant-card-head-wrapper) {
  min-height: 0;
}

.entities :deep(.ant-card-head-title) {
  padding: 0;
}

.entities :deep(.ant-card-extra) {
  padding: 0;
}

.entities__details-btn {
  background: transparent;
  border-color: #5a6678;
  color: #cfd9e6;
}

.entities__details-btn:hover {
  border-color: hsl(199, 88%, 66%);
  color: hsl(199, 88%, 66%);
}

.entities__title {
  color: #cfd9e6;
  font-size: 16px;
  font-weight: 600;
  letter-spacing: 0.4px;
}

.entity-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  background: rgba(15, 21, 32, 0.6);
  border: 1px solid #3a4452;
  color: var(--entities-text);
  font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
  font-size: 12px;
  line-height: 1.4;
}

.entity-chip__dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.entity-chip__label {
  letter-spacing: 0.3px;
}

.entity-chip__count {
  color: var(--highlight);
  font-weight: 600;
}
</style>

<style>
/* Modal content is teleported to document.body, so it can't be reached by
   the scoped styles above - themed globally under its own wrapper class. */
.entities-details-modal .ant-modal-content {
  background: #1a2230;
  color: #ececec;
}

.entities-details-modal .ant-modal-header {
  background: #1a2230;
  border-bottom: 1px solid #444;
}

.entities-details-modal .ant-modal-title {
  color: #cfd9e6;
}

.entities-details-modal .ant-modal-close {
  color: #cfd9e6;
}

.entities-details-modal .details-section {
  margin-bottom: 16px;
}

.entities-details-modal .details-section:last-child {
  margin-bottom: 0;
}

.entities-details-modal .details-section__title {
  margin: 0 0 8px;
  font-size: 14px;
  font-weight: 600;
  color: hsl(199, 88%, 66%);
}

.entities-details-modal .details-subsection {
  margin-top: 6px;
}

.entities-details-modal .uav-select {
  width: 160px;
  margin: 10px 0 4px;
}

.entities-details-modal .uav-select .ant-select-selector {
  background: #3a4452;
  border-color: #3a4452;
  color: #ececec;
}

.entities-details-modal .uav-select .ant-select-arrow {
  color: #9aa7b8;
}

.uav-select-dropdown.ant-select-dropdown {
  background: #1a2230;
  border: 1px solid #3a4452;
}

.uav-select-dropdown .ant-select-item {
  color: #ececec;
}

.uav-select-dropdown .ant-select-item-option-active:not(.ant-select-item-option-disabled) {
  background: #2a3340;
}

.uav-select-dropdown .ant-select-item-option-selected:not(.ant-select-item-option-disabled) {
  background: hsl(199, 88%, 30%);
  color: #ececec;
}

.entities-details-modal .kv-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 4px 0;
  border-bottom: 1px solid #2a3340;
  font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
  font-size: 13px;
}

.entities-details-modal .kv-row__key {
  color: #9aa7b8;
}

.entities-details-modal .kv-row__value {
  color: #ececec;
  text-align: right;
  word-break: break-all;
}

.entities-details-modal .kv-note {
  margin: 6px 0 0;
  font-size: 11.5px;
  line-height: 1.5;
  color: #7c8797;
}

.entities-details-modal .kv-note code {
  color: #9aa7b8;
}
</style>
