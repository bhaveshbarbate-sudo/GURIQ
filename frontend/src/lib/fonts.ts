import Inter from "next/font/local";
import Space_Grotesk from "next/font/local";

export const InterFont = Inter({
  src: "../../public/fonts/inter-latin-variable-normal.woff2",
  variable: "--font-inter",
  display: "swap",
  preload: true,
});

export const Space_GroteskFont = Space_Grotesk({
  src: "../../public/fonts/space-grotesk-latin-variable-wghtOnly-normal.woff2",
  variable: "--font-space-grotesk",
  display: "swap",
  preload: true,
});