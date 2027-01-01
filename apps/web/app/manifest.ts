import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "V&I Cinema Studio",
    short_name: "V&I Studio",
    description:
      "Private local-first 3D storytelling video creator and review studio over Tailscale.",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#0e1014",
    theme_color: "#0e1014",
    orientation: "portrait-primary",
    icons: [
      {
        src: "/icon.svg",
        sizes: "any",
        type: "image/svg+xml",
        purpose: "any",
      },
    ],
  };
}
