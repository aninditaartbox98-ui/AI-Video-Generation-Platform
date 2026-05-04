/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        surface: {
          DEFAULT: "#1a1d27",
          2: "#22263a",
          3: "#2a2f45",
        },
        border: "#2e3350",
        accent: {
          DEFAULT: "#6c63ff",
          dim: "#4e47cc",
          light: "#8b85ff",
        },
      },
      fontFamily: {
        sans: ["-apple-system", "BlinkMacSystemFont", "Segoe UI", "Roboto", "sans-serif"],
        mono: ["SF Mono", "Fira Code", "Consolas", "monospace"],
      },
      animation: {
        "spin-slow": "spin 3s linear infinite",
        "fade-in": "fadeIn 0.3s ease forwards",
        "pulse-glow": "pulseGlow 2s ease-in-out infinite",
      },
      backgroundImage: {
        "gradient-radial": "radial-gradient(var(--tw-gradient-stops))",
        "gradient-accent": "linear-gradient(135deg, #6c63ff, #38bdf8)",
      },
      boxShadow: {
        "glow-accent": "0 0 20px rgba(108, 99, 255, 0.3)",
        "glow-emerald": "0 0 20px rgba(52, 211, 153, 0.2)",
      },
    },
  },
  plugins: [],
};
