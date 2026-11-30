<script setup lang="ts">
import DefaultTheme from "vitepress/theme";

const { Layout } = DefaultTheme;
</script>

<template>
  <Layout>
    <template #nav-bar-content-after>
      <a
        class="bmc-link"
        href="https://buymeacoffee.com/taurgis"
        target="_blank"
        rel="noopener noreferrer"
      >
        <img
          src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png"
          alt="Buy me a coffee"
        />
      </a>
    </template>
  </Layout>
</template>

<style scoped>
.bmc-link {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  margin-inline: 16px 4px;
  line-height: 0;
  border-radius: 8px;
}

.bmc-link img {
  height: 32px;
  width: auto;
}

.bmc-link:focus-visible {
  outline: 2px solid var(--vp-c-brand-1);
  outline-offset: 2px;
}

@media (min-width: 768px) {
  .bmc-link img {
    height: 40px;
  }
}
</style>
