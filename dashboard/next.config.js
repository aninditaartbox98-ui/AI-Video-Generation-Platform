/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  // NOTE: No rewrites here. All /api/v1/* traffic is handled by
  // pages/api/v1/[...path].ts which injects the X-API-Key from the
  // session cookie before forwarding to the backend.
};

module.exports = nextConfig;
