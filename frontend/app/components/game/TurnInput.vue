<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useGameStore } from '~/stores/game'

defineProps<{ error?: string | null }>()
const emit = defineEmits<{ submit: [{ action?: { type: string, target: string | null }, message?: string }] }>()

const store = useGameStore()
const turn = computed(() => store.pendingTurn)
const isMessageTurn = computed(() => turn.value?.action === 'speak' || turn.value?.action === 'wolf_chat')

const target = ref<string | null>(null)
const abstain = ref(false)
const message = ref('')

// Reset the local draft whenever a new turn opens.
watch(turn, () => { target.value = null; abstain.value = false; message.value = '' })

function nameOf(id: string): string {
  return store.agentById(id)?.name ?? id
}

function choose(id: string) { target.value = id; abstain.value = false }
function chooseAbstain() { abstain.value = true; target.value = null }

function submit() {
  if (!turn.value) return
  if (isMessageTurn.value) {
    emit('submit', { message: message.value })
  } else {
    emit('submit', { action: { type: turn.value.action, target: abstain.value ? null : target.value } })
  }
}

const submitDisabled = computed(() => {
  if (!turn.value) return true
  if (isMessageTurn.value) return false
  return target.value === null && !abstain.value
})
</script>

<template>
  <section v-if="turn" class="turn">
    <h2 class="turn__label">Your move · {{ turn.action.replace('_', ' ') }}</h2>

    <div v-if="isMessageTurn" class="turn__msg">
      <textarea
        v-model="message"
        data-test="turn-message"
        class="turn__textarea"
        rows="3"
        placeholder="Say something to the table…"
      />
    </div>

    <ul v-else class="turn__targets">
      <li v-for="id in turn.targets" :key="id">
        <button
          type="button"
          class="turn__target"
          :class="{ 'turn__target--on': target === id }"
          :data-target="id"
          @click="choose(id)"
        >{{ nameOf(id) }}</button>
      </li>
      <li v-if="turn.allow_abstain">
        <button
          type="button"
          class="turn__target turn__target--abstain"
          :class="{ 'turn__target--on': abstain }"
          data-test="turn-abstain"
          @click="chooseAbstain"
        >Abstain</button>
      </li>
    </ul>

    <p v-if="error" class="turn__error">{{ error }}</p>

    <button type="button" class="turn__submit" data-test="turn-submit" :disabled="submitDisabled" @click="submit">
      Commit
    </button>
  </section>
</template>

<style scoped>
.turn {
  border: 1px solid var(--gold, #c9a227);
  padding: 1rem;
  margin-top: 0.8rem;
  background: rgba(201, 162, 39, 0.06);
}
.turn__label {
  margin: 0 0 0.6rem;
  font-size: 0.7rem;
  letter-spacing: 0.22em;
  text-transform: uppercase;
  color: var(--gold-bright, #e6c34a);
}
.turn__targets { list-style: none; display: flex; flex-wrap: wrap; gap: 0.5rem; margin: 0; padding: 0; }
.turn__target {
  padding: 0.5em 1em;
  font: inherit;
  color: var(--bone, #e8e2d4);
  background: transparent;
  border: 1px solid var(--edge, #444);
  cursor: pointer;
}
.turn__target--on { border-color: var(--gold-bright, #e6c34a); color: var(--gold-bright, #e6c34a); }
.turn__textarea { width: 100%; background: rgba(0, 0, 0, 0.3); color: var(--bone, #e8e2d4); border: 1px solid var(--edge, #444); padding: 0.5rem; }
.turn__error { color: var(--crimson, #c0392b); font-size: 0.8rem; margin: 0.5rem 0 0; }
.turn__submit {
  margin-top: 0.8rem;
  padding: 0.6em 1.6em;
  font: inherit;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  color: var(--ink, #0b0b0b);
  background: var(--gold, #c9a227);
  border: none;
  cursor: pointer;
}
.turn__submit:disabled { opacity: 0.4; cursor: default; }
</style>
