<!--
  Official yellow Buy Me a Coffee button, in the navbar slot that follows
  the GitHub icon. The artwork is Buy Me a Coffee's v2 default-yellow button
  (https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png), kept in
  public/ so the navbar does not depend on that CDN, and scaled to the nav bar.
  https://vitepress.dev/guide/extending-default-theme#layout-slots
-->
<template>
  <a
    class="bmc-link"
    href="https://buymeacoffee.com/taurgis"
    target="_blank"
    rel="noopener noreferrer"
  >
    <img
      src="/buy-me-a-coffee.png"
      alt="Buy me a coffee"
      width="143"
      height="40"
    />
  </a>
</template>

<style scoped>
.bmc-link {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  margin-inline: 8px 0;
  line-height: 0;
  border-radius: 8px;
  text-decoration: none;
}

.bmc-link img {
  display: block;
  height: 32px;
  width: auto;
}

.bmc-link:focus-visible {
  outline: 2px solid var(--vp-c-brand-1);
  outline-offset: 2px;
}

@media (min-width: 768px) {
  .bmc-link {
    margin-inline: 12px 2px;
  }

  .bmc-link img {
    height: 40px;
  }
}

/* Phones: keep the official button beside the menu control without crowding the title. */
@media (max-width: 380px) {
  .bmc-link {
    margin-inline: 4px 0;
  }

  .bmc-link img {
    height: 28px;
  }
}
</style>
