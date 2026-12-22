/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        ha: {
          primary: "#03a9f4",
          dark: "#0288d1"
        }
      }
    }
  },
  plugins: []
};
