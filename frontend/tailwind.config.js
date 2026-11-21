/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#17191c",
        line: "#dfe3e7",
        panel: "#f3f5f7",
        accent: "#202326",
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
