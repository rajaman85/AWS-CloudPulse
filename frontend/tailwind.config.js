/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        nb: {
          yellow: "#ffe17c",
          charcoal: "#171e19",
          sage: "#b7c6c2",
          white: "#ffffff",
          offwhite: "#f4f4f5",
          black: "#000000",
        },
      },
      fontFamily: {
        display: ["'Cabinet Grotesk'", "sans-serif"],
        sans: ["'Satoshi'", "system-ui", "-apple-system", "sans-serif"],
        mono: ["'JetBrains Mono'", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      boxShadow: {
        "nb-sm": "4px 4px 0px 0px #000000",
        "nb-lg": "8px 8px 0px 0px #000000",
        "nb-yellow": "4px 4px 0px 0px #ffe17c",
        "nb-hover": "2px 2px 0px 0px #000000",
      },
    },
  },
  plugins: [],
};
