<script setup lang="ts">
defineProps<{
  title: string
  description?: string
  dependency?: string
}>()
</script>

<template>
  <section class="panel placeholder-page">
    <h2 class="panel-title">{{ title }}</h2>
    <p v-if="description" class="placeholder-desc">{{ description }}</p>
    <div v-if="dependency" class="placeholder-dep">
      <span class="dep-label">待接入阶段</span>
      <span>{{ dependency }}</span>
    </div>
  </section>
</template>
