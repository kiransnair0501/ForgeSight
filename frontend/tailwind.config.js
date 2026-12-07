/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#242424",
        line: "#d9dfe5",
        panel: "#f5f6f8",
        accent: "#005ca8",
        highlight: "#2459a8",
        lavender: "#dbe5f4",
        warning: "#a4510a",
        slate: {
          500: "#535b65"
        }
      },
      boxShadow: {
        soft: "0 2px 8px rgba(24, 36, 52, 0.06)"
      }
    }
  },
  plugins: []
};
