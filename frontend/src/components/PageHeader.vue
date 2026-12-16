<script setup>
defineProps({ title: String, sub: String })
</script>

<template>
  <div class="page-head">
    <div>
      <h1>{{ title }}</h1>
      <div class="sub">{{ sub }}</div>
    </div>
    <slot />
  </div>
</template>
