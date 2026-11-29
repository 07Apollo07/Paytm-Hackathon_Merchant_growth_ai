import type { MetadataRoute } from "next"

// PWA manifest (CLAUDE.md: mobile-first PWA).
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Paytm Saakh",
    short_name: "Saakh",
    description: "Your business partner on Paytm: stock, khata, money and loans.",
    start_url: "/app",
    display: "standalone",
    background_color: "#F4F7FB",
    theme_color: "#002E6E",
    icons: [{ src: "/favicon.ico", sizes: "any", type: "image/x-icon" }],
  }
}
