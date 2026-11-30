import { defineConfig } from "vitepress";
import type { HeadConfig } from "vitepress";

// https://vitepress.dev/reference/site-config

const siteUrl = "https://solis.rhino-inquisitor.com/";
const repoUrl = "https://github.com/taurgis/ha-solis";
const siteName = "Solis for Home Assistant";
const siteDescription =
  "Read Solis inverters, batteries and plants in Home Assistant from SolisCloud or a data logger on your network. Read-only.";

function canonicalUrl(relativePath: string): string {
  const route = relativePath.replace(/(^|\/)index\.md$/, "$1").replace(/\.md$/, "");
  const withExtension = route === "" || route.endsWith("/") ? route : `${route}.html`;
  return new URL(withExtension, siteUrl).href;
}

export default defineConfig({
  title: "Solis for HA",
  titleTemplate: `:title | ${siteName}`,
  description: siteDescription,
  lang: "en-US",
  lastUpdated: true,

  // Custom domain https://solis.rhino-inquisitor.com, served from the site root.
  // Links keep the .html suffix this site already publishes.
  base: "/",
  sitemap: { hostname: siteUrl },

  head: [
    ["link", { rel: "icon", type: "image/png", href: "/favicon.png" }],
    ["link", { rel: "apple-touch-icon", href: "/favicon.png" }],
    ["meta", { name: "theme-color", content: "#b06118" }],
    ["meta", { name: "theme-color", content: "#e88020", media: "(prefers-color-scheme: dark)" }],
    ["meta", { property: "og:site_name", content: siteName }],
    ["meta", { property: "og:locale", content: "en_US" }],
    ["meta", { name: "twitter:card", content: "summary" }],
  ],

  transformPageData(pageData) {
    const url = canonicalUrl(pageData.relativePath);
    const title =
      pageData.frontmatter.layout === "home" ? siteName : `${pageData.title} | ${siteName}`;
    const description = pageData.description || siteDescription;
    const head: HeadConfig[] = [
      ["link", { rel: "canonical", href: url }],
      ["meta", { property: "og:type", content: "website" }],
      ["meta", { property: "og:url", content: url }],
      ["meta", { property: "og:title", content: title }],
      ["meta", { property: "og:description", content: description }],
    ];
    pageData.frontmatter.head = [...(pageData.frontmatter.head ?? []), ...head];
  },

  themeConfig: {
    logo: { src: "/favicon.png", alt: "" },
    siteTitle: "Solis",

    nav: [
      {
        text: "Get started",
        link: "/installation",
        activeMatch: "^/(installation|configuration)",
      },
      {
        text: "Sensors",
        link: "/entities",
        activeMatch: "^/(entities|data-update|use-cases|examples|screenshots)",
      },
      {
        text: "Help",
        link: "/troubleshooting",
        activeMatch: "^/(troubleshooting|limitations|removal)",
      },
      { text: "Research", link: "/research/solis-api", activeMatch: "^/research/" },
    ],

    sidebar: [
      {
        text: "Start here",
        items: [
          { text: "Home", link: "/" },
          { text: "Installation", link: "/installation" },
          { text: "Configuration", link: "/configuration" },
        ],
      },
      {
        text: "Use it",
        items: [
          { text: "Entities", link: "/entities" },
          { text: "Data updates", link: "/data-update" },
          { text: "Use cases", link: "/use-cases" },
          { text: "Examples", link: "/examples" },
          { text: "Lab screenshots", link: "/screenshots" },
        ],
      },
      {
        text: "Help",
        items: [
          { text: "Limitations", link: "/limitations" },
          { text: "Troubleshooting", link: "/troubleshooting" },
          { text: "Removal", link: "/removal" },
        ],
      },
      {
        text: "Research",
        items: [
          { text: "Solis API and local access", link: "/research/solis-api" },
          { text: "Dongles and gateways", link: "/research/dongles" },
          { text: "Solarman local protocol", link: "/research/solarman-local" },
          { text: "S2-WL-ST local reads", link: "/research/s2-wl-st" },
          { text: "Solis web page stick", link: "/research/web-page-stick" },
        ],
      },
    ],

    socialLinks: [{ icon: "github", link: repoUrl }],

    search: {
      provider: "local",
      options: {
        miniSearch: { searchOptions: { boost: { title: 4, text: 2, titles: 1 } } },
      },
    },

    editLink: {
      pattern: `${repoUrl}/edit/main/docs/:path`,
      text: "Suggest a change to this page",
    },

    lastUpdated: { text: "Last updated" },

    outline: { level: [2, 3], label: "On this page" },

    footer: {
      message:
        "Apache-2.0 licensed community project. Not affiliated with or endorsed by Ginlong (Ningbo) Technologies or Solis.",
      copyright: `<a href="${repoUrl}">taurgis/ha-solis</a>`,
    },
  },
});
