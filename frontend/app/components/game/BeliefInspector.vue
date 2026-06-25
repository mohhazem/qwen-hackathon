<script setup lang="ts">
import { computed } from 'vue'
import { useGameStore } from '~/stores/game'
import { rankSuspicion, suspicionColor } from '~/utils/beliefs'

const store = useGameStore()

const beliefs = computed(() => store.inspectedBeliefs)
const focusedName = computed(() => {
  const id = store.focusedSeatId
  return id ? (store.agentById(id)?.name ?? id) : ''
})
const ranked = computed(() => (beliefs.value ? rankSuspicion(beliefs.value.suspicion) : []))

function name(id: string): string {
  return store.agentById(id)?.name ?? id
}
function pct(v: number): string {
  return `${Math.round(v * 100)}%`
}
</script>

<template>
  <section class="beliefs">
    <h2 class="beliefs__label">Beliefs</h2>
    <div class="beliefs__scroll">
      <template v-if="beliefs">
        <h3 class="beliefs__who">{{ focusedName }}</h3>

        <p class="beliefs__cap">Suspicion</p>
        <ul class="beliefs__bars">
          <li v-for="r in ranked" :key="r.agentId" class="bar">
            <span class="bar__name">{{ name(r.agentId) }}</span>
            <span class="bar__track">
              <span class="bar__fill" :style="{ width: pct(r.value), background: suspicionColor(r.value) }" />
            </span>
            <span class="bar__val">{{ pct(r.value) }}</span>
          </li>
          <li v-if="!ranked.length" class="beliefs__none">— no reads yet —</li>
        </ul>

        <p class="beliefs__cap">Known facts</p>
        <ul class="beliefs__facts">
          <li v-for="(f, i) in beliefs.known_facts" :key="i">{{ f }}</li>
          <li v-if="!beliefs.known_facts.length" class="beliefs__none">—</li>
        </ul>

        <p class="beliefs__cap">Notes</p>
        <p class="beliefs__text">{{ beliefs.notes || '—' }}</p>

        <p class="beliefs__cap">Strategy</p>
        <p class="beliefs__text">{{ beliefs.strategy || '—' }}</p>
      </template>

      <p v-else class="beliefs__empty dots">No beliefs recorded yet</p>
    </div>
  </section>
</template>

<style scoped>
.beliefs {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border: 1px solid var(--edge-soft);
  background: var(--ink-deep);
}
.beliefs__label {
  margin: 0;
  padding: 0.75rem 1rem 0.55rem;
  font-size: 0.64rem;
  font-weight: 500;
  letter-spacing: 0.28em;
  text-transform: uppercase;
  color: var(--bone-faint);
  border-bottom: 1px solid var(--edge-soft);
}
.beliefs__scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 0.8rem 1rem 1rem;
}
.beliefs__who {
  margin: 0 0 0.6rem;
  font-family: var(--font-display);
  font-size: 0.95rem;
  letter-spacing: 0.12em;
  color: var(--accent);
}
.beliefs__cap {
  margin: 1rem 0 0.4rem;
  font-size: 0.6rem;
  letter-spacing: 0.26em;
  text-transform: uppercase;
  color: var(--bone-faint);
}
.beliefs__bars { list-style: none; margin: 0; padding: 0; }
.bar {
  display: grid;
  grid-template-columns: 5.5rem 1fr 2.5rem;
  align-items: center;
  gap: 0.5rem;
  padding: 0.18rem 0;
}
.bar__name {
  font-size: 0.72rem;
  color: var(--bone-dim);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.bar__track {
  height: 7px;
  background: var(--ink-raised);
  border: 1px solid var(--edge-soft);
  overflow: hidden;
}
.bar__fill { display: block; height: 100%; transition: width 0.5s, background 0.5s; }
.bar__val { font-size: 0.66rem; text-align: right; color: var(--bone-faint); }
.beliefs__facts { margin: 0; padding-left: 1rem; }
.beliefs__facts li { font-size: 0.74rem; line-height: 1.5; color: var(--bone-dim); }
.beliefs__text {
  margin: 0;
  font-size: 0.76rem;
  line-height: 1.55;
  color: var(--bone);
}
.beliefs__none { list-style: none; color: var(--bone-faint); font-size: 0.72rem; }
.beliefs__empty {
  margin-top: 2rem;
  text-align: center;
  font-size: 0.75rem;
  color: var(--bone-faint);
}
</style>
