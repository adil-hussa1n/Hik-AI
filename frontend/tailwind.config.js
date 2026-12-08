/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        surface: {
          950: "#070b14",
          900: "#0b1120",
          850: "#111827",
          800: "#162033",
        },
      },
    },
  },
  plugins: [],
};
