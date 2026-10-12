# DrivePulse frontend

The frontend was imported from a v0 Next.js export.

## Run locally

Use Node.js and the pnpm version declared in `package.json` (`12.3.4`). From this directory:

```powershell
pnpm install
pnpm dev
```

Open the local URL printed by the development server, normally `http://localhost:3000`.
The homepage is at `/`; the chat demo is at `/workspace`.

To create and run a production build:

```powershell
pnpm build
pnpm start
```

## Structure

- `app/`: Next.js routes, layout, and global styles.
- `components/`: homepage, site, workspace, and shared UI components.
- `lib/demo/`: demo cases, sources, types, and prepared-response logic.
- `public/`: static assets.

The application currently uses demo data and prepared responses. Backend, model, and RAG integrations remain to be implemented. The empty `src/` folders belong to the earlier scaffold; the imported application uses the root `app/`, `components/`, and `lib/` folders instead.

The export's configuration allows builds to ignore TypeScript errors; a successful build alone does not establish type correctness.
