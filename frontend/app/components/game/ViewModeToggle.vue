<script setup lang="ts">
import { computed } from 'vue'
import { useGameStore } from '~/stores/game'

const store = useGameStore()

const isSeat = computed(() => store.viewMode === 'seat')
const seatName = computed(() => {
  const id = store.focusedSeatId
  return id ? (store.agentById(id)?.name ?? id) : ''
})
</script>

<template>
  <div class="vmt">
    <div class="vmt__switch">
      <button class="vmt__opt" :class="{ 'vmt__opt--on': !isSeat }" @click="store.setViewMode('god')">God-view</button>
      <button class="vmt__opt" :class="{ 'vmt__opt--on': isSeat }" @click="store.setViewMode('seat')">Per-seat</button>
    </div>
    <span v-if="isSeat && seatName" class="vmt__as">Viewing as: {{ seatName }}</span>
    <span v-else-if="isSeat" class="vmt__as vmt__as--pick">Select a seat ↙</span>
  </div>
</template>

<style scoped>
.vmt {
  display: flex;
  align-items: center;
  gap: 0.8rem;
}
.vmt__switch {
  display: flex;
  border: 1px solid var(--edge-soft);
}
.vmt__opt {
  padding: 0.4em 0.9em;
  font-family: var(--font-mono);
  font-size: 0.6rem;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--bone-faint);
  background: transparent;
  border: 0;
  cursor: pointer;
  transition: color 0.3s, background 0.3s;
}
.vmt__opt--on { color: var(--ink); background: var(--gold); }
.vmt__as {
  font-size: 0.62rem;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: var(--gold-bright);
}
.vmt__as--pick { color: var(--bone-faint); }
</style>
