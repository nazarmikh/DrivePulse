/** @type {import('next').NextConfig} */
const nextConfig = {
  devIndicators: false, // Keep the mobile attachment corner free of development controls.
  distDir: process.env.DRIVEPULSE_TEST_DIST_DIR || '.next',
  typescript: {
    ignoreBuildErrors: false,
  },
  images: {
    unoptimized: true,
  },
}

export default nextConfig
