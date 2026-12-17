/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: "#070b14",
        command: "#0d1424",
        panel: "#111b2e",
        borderline: "#1e2d4a",
      },
    },
  },
  plugins: [],
};
