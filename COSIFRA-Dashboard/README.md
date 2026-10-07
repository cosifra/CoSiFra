# CoSiFra · Co-Simulation Dashboard

A Vue 3 dashboard for monitoring co-simulation federates (Veins, AirMobiSim, SUMO, space_Veins, Application, CoSiFra).

## Stack

- **Vue 3** (Composition API, `<script setup>`)
- **Vite** — fast dev server & build
- **Ant Design Vue** — enterprise UI components
- **Pinia** — official state management for Vue 3 (Vuex successor)
- **Vue Router** — for future multi-page routing

## Getting Started

```bash
npm install
npm run dev
```

The app will start on http://localhost:5173.

## Build

```bash
npm run build
npm run preview
```

## Project Structure

```
src/
├── assets/             # Logos and static images
│   ├── 6gtwinlogo.png      # Top-right brand logo
│   ├── cosifralogo.png     # Top-left brand logo (also fallback for Application)
│   ├── veins.png           # Federate icons used by SimulatorCard
│   ├── mobisim.png
│   ├── sumo.png
│   ├── spaceveins.png
│   └── cosfifra.png
├── components/         # Reusable UI components
│   ├── Navbar.vue
│   ├── ProgressBar.vue
│   ├── SimulatorCard.vue
│   ├── Sparkline.vue
│   ├── EntitiesPanel.vue
│   └── TerminalOutput.vue
├── stores/             # Pinia stores
│   └── simulation.js
├── views/              # Page-level components
│   └── Dashboard.vue
├── router/             # Vue Router config
│   └── index.js
├── App.vue
└── main.js
```
