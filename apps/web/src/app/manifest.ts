import type { MetadataRoute } from "next";

import messages from "../../messages/en.json";

/** What a phone uses for a shortcut on its home screen. */
export default function manifest(): MetadataRoute.Manifest {
  const icon = { src: "/app-icon.png", sizes: "512x512", type: "image/png" };
  return {
    name: messages.app.name,
    short_name: messages.app.name,
    start_url: "/",
    display: "browser",
    background_color: "#ffffff",
    // Android cuts icons into its own shape. The logo is small enough to stay whole.
    icons: [
      { ...icon, purpose: "any" },
      { ...icon, purpose: "maskable" },
    ],
  };
}
