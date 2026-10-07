<script setup>
import { onMounted } from 'vue'
import { storeToRefs } from 'pinia'
import { RouterLink } from 'vue-router'
import { useSimulationStore } from '@/stores/simulation'
import cosifraLogo from '@/assets/cosifralogo.png'
import sixGTwinLogo from '@/assets/6gtwinlogo.png'

const store = useSimulationStore()
const { activeScenario } = storeToRefs(store)

onMounted(() => {
  store.loadActiveScenario()
})
</script>

<template>
  <header class="navbar">
    <div class="navbar__brand">
      <img :src="cosifraLogo" alt="CoSiFra" class="navbar__logo" />
      <span class="navbar__subtitle">Co-Simulation Dashboard</span>
      <RouterLink
        v-if="activeScenario?.slug"
        to="/manager"
        class="navbar__scenario"
        :title="`Active scenario: ${activeScenario.city}, ${activeScenario.country} — click to manage`"
      >
        📍 {{ activeScenario.city }}, {{ activeScenario.country }}
      </RouterLink>
    </div>
    <nav class="navbar__links">
      <RouterLink to="/" class="navbar__link" active-class="navbar__link--active" exact-active-class="navbar__link--active">
        Dashboard
      </RouterLink>
      <RouterLink to="/manager" class="navbar__link" active-class="navbar__link--active">
        Manager
      </RouterLink>
    </nav>
    <img :src="sixGTwinLogo" alt="6G TWIN" class="navbar__logo navbar__logo--right" />
  </header>
</template>

<style scoped>
.navbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 5px 15px;
  background: linear-gradient(180deg, #d9eef9 0%, #bfe2f3 100%);
  border-bottom: 1px solid #8fc7e0;
  min-height: 50px;
  flex-shrink: 0;
}

.navbar__brand {
  display: flex;
  align-items: center;
  gap: 14px;
}

.navbar__logo {
  height: 35px;
  width: auto;
  display: block;
}

.navbar__logo--right {
  height: 35px;
}

.navbar__subtitle {
  font-size: 16px;
  color: #2a3a4a;
  font-weight: 500;
  letter-spacing: 0.2px;
}

.navbar__scenario {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 10px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.55);
  border: 1px solid rgba(45, 143, 187, 0.4);
  color: #1f3b54;
  font-size: 12.5px;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
  transition: background-color 0.15s ease;
}

.navbar__scenario:hover {
  background: #ffffff;
}

.navbar__links {
  display: flex;
  gap: 6px;
  margin-left: auto;
  margin-right: 20px;
}

.navbar__link {
  padding: 6px 14px;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  color: #2a3a4a;
  text-decoration: none;
  transition: background-color 0.15s ease, color 0.15s ease;
}

.navbar__link:hover {
  background: rgba(255, 255, 255, 0.5);
}

.navbar__link--active {
  background: #ffffff;
  color: #1f3b54;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.15);
}

@media (max-width: 720px) {
  .navbar__subtitle {
    font-size: 15px;
  }
  .navbar__logo {
    height: 36px;
  }
  .navbar__links {
    margin-right: 10px;
    gap: 2px;
  }
  .navbar__link {
    padding: 5px 8px;
    font-size: 12.5px;
  }
  .navbar__scenario {
    display: none;
  }
}
</style>
