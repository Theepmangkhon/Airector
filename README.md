# Airector — Frontend starter

A React + Vite + Tailwind CSS frontend starter for the Airector AI short-film production platform.

## Requirements
- Node.js 18.18+ (Node 20 LTS recommended)
- npm

## Run locally
```bash
npm install
npm run dev
```
Open the local URL printed by Vite (usually http://localhost:5173).

## Production build
```bash
npm run build
npm run preview
```

## Current frontend scope
- Dark creative-studio shell with orange accent
- Responsive sidebar and top navigation
- Overview dashboard with sample project/activity/token data
- New project modal with generation mode, visual style and duration controls
- Placeholder routes/views for Projects, Characters, Media Library, Plans & Tokens and Settings
- Mock data only; no backend, authentication, payment, AI provider or database integration

## Next implementation pass
Replace mock data and placeholder screens with the exact frame-by-frame Figma layout. The supplied SRS describes Text to Video, Image to Video and Flash Generation; visual styles (3D Cartoon, Niji, 2D Cartoon, Cinematic); 10/30/60-minute duration choices; story and character approval; scene/video generation; token wallet and membership. Those workflows are represented only as frontend starting points here.
