/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#06101c",
          900: "#0a1628",
          800: "#102037",
          700: "#17304d",
        },
        brand: {
          50: "#eef7f6",
          100: "#d5ecea",
          200: "#addad6",
          500: "#149188",
          600: "#0f766e",
          700: "#115e59",
        },
        cyan: {
          glow: "#22d3ee",
        },
        teal: {
          glow: "#2dd4bf",
        },
      },
      fontFamily: {
        sans: ["Inter", "Plus Jakarta Sans", "Segoe UI", "system-ui", "sans-serif"],
        display: ["Plus Jakarta Sans", "Inter", "Segoe UI", "sans-serif"],
      },
      boxShadow: {
        card: "0 1px 3px rgba(15, 23, 42, 0.04), 0 6px 16px -4px rgba(15, 23, 42, 0.05)",
        "card-hover": "0 4px 12px rgba(15, 23, 42, 0.06), 0 12px 24px -6px rgba(15, 23, 42, 0.08)",
        panel: "0 12px 36px -8px rgba(15, 23, 42, 0.12)",
      },
    },
  },
  plugins: [],
};
