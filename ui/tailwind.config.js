/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        // Distinctive choice — avoids Inter/Roboto/Arial generic AI aesthetic.
        sans: ['"IBM Plex Sans"', "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "Menlo", "monospace"],
      },
      colors: {
        ink: {
          50: "#f7f7f6",
          100: "#e7e7e3",
          400: "#7c7a72",
          800: "#26241f",
          900: "#15140f",
        },
        accent: {
          400: "#d97706",
          500: "#b45309",
          600: "#92400e",
        },
        ok: { 400: "#16a34a", 500: "#15803d" },
        warn: { 400: "#facc15" },
        bad: { 400: "#dc2626" },
      },
    },
  },
  plugins: [],
};
