/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#17202A",
        panel: "#FFFFFF",
        line: "#D9E2EC",
        skyops: "#246B5F",
        warning: "#B7791F",
        danger: "#B83232"
      }
    }
  },
  plugins: []
};
