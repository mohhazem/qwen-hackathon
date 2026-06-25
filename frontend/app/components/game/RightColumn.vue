<script setup lang="ts">
import { ref, watch } from 'vue'
import { useGameStore } from '~/stores/game'

const store = useGameStore()
const tab = ref<'ledger' | 'beliefs'>('ledger')

// Clicking a seat (sets focusedSeatId) flips this column to the Beliefs tab.
watch(() => store.focusedSeatId, (id) => {
  if (id) tab.value = 'beliefs'
})
</script>

<template>
  <aside class="rc">
    <div class="rc__tabs">
      <button class="rc__tab" :class="{ 'rc__tab--on': tab === 'ledger' }" @click="tab = 'ledger'">Ledger</button>
      <button class="rc__tab" :class="{ 'rc__tab--on': tab === 'beliefs' }" @click="tab = 'beliefs'">Beliefs</button>
    </div>
    <EventLog v-show="tab === 'ledger'" class="rc__panel" />
    <BeliefInspector v-show="tab === 'beliefs'" class="rc__panel" />
  </aside>
</template>

<style scoped>
.rc {
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.rc__tabs {
  display: flex;
  gap: 0.4rem;
  margin-bottom: 0.6rem;
}
.rc__tab {
  flex: 1;
  padding: 0.5em 0;
  font-family: var(--font-mono);
  font-size: 0.62rem;
  letter-spacing: 0.22em;
  text-transform: uppercase;
  color: var(--bone-faint);
  background: transparent;
  border: 1px solid var(--edge-soft);
  cursor: pointer;
  transition: color 0.3s, border-color 0.3s;
}
.rc__tab--on { color: var(--gold-bright); border-color: rgba(201, 162, 39, 0.55); }
.rc__panel { flex: 1; min-height: 0; }
</style>
