import type { Theme } from "vitepress";
import DefaultTheme from "vitepress/theme";
import { h } from "vue";
import BuyMeACoffeeButton from "./components/BuyMeACoffeeButton.vue";
import SolisFlowHero from "./components/SolisFlowHero.vue";
import "./custom.css";

// The home page hero image shows the two ways Home Assistant reads a Solis
// inverter: the stick on the local network, and SolisCloud. The coffee button
// uses the navbar slot just after the GitHub icon.
// https://vitepress.dev/guide/extending-default-theme#layout-slots
export default {
  extends: DefaultTheme,
  Layout() {
    return h(DefaultTheme.Layout, null, {
      "home-hero-image": () => h(SolisFlowHero),
      "nav-bar-content-after": () => h(BuyMeACoffeeButton),
    });
  },
  enhanceApp() {
    if (typeof window === "undefined") return;
    // The default theme's phone menu ignores Escape; close it and hand
    // focus back to the button that opened it.
    window.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || !document.querySelector(".VPNavScreen")) return;
      const toggle = document.querySelector<HTMLButtonElement>(".VPNavBarHamburger");
      toggle?.click();
      toggle?.focus();
    });
    // Desktop screenshots shrink to a few pixels of text on a phone; a tap
    // opens the image at full size, where the browser can zoom it.
    document.addEventListener("click", (event) => {
      const target = event.target;
      if (!(target instanceof HTMLImageElement) || target.closest("a")) return;
      if (!target.closest(".vp-doc")) return;
      window.open(target.currentSrc || target.src, "_blank", "noopener");
    });
  },
} satisfies Theme;
