# Bid Workflow Frontend

React 18 + TypeScript 5 frontend for the opportunity aggregation & subscription system.

## Prerequisites

- Node.js 18+
- npm or yarn

## Setup

### 1. Install Dependencies

```bash
cd frontend
npm install
# or
yarn install
```

### 2. Start Development Server

```bash
npm run dev
# or
yarn dev
```

Access at: http://localhost:3000

## Building for Production

```bash
npm run build
# or
yarn build
```

## Testing

### Unit Tests (Vitest)

```bash
npm run test
# or
yarn test
```

### E2E Tests (Playwright)

```bash
npm run test:e2e
# or
yarn test:e2e
```

## Project Structure

```
frontend/
├── src/
│   ├── components/          # Reusable React components
│   │   ├── OpportunityTable.tsx
│   │   ├── SubscriptionForm.tsx
│   │   ├── ValidationBadge.tsx
│   │   └── PlatformHealth.tsx
│   ├── pages/              # Page-level components
│   │   ├── OpportunityDashboard.tsx
│   │   └── SubscriptionManager.tsx
│   ├── services/           # API client services
│   │   ├── opportunityService.ts
│   │   └── subscriptionService.ts
│   └── store/              # Redux Toolkit state management
├── tests/
│   └── e2e/               # Playwright E2E tests
├── package.json
├── tsconfig.json
└── vite.config.ts
```

## Key Technologies

- **React 18**: Modern React with Concurrent Features
- **TypeScript 5**: Type safety and developer experience
- **Ant Design 5**: Enterprise-grade UI components
- **Redux Toolkit**: State management
- **Vite 5**: Fast build tool and dev server
- **Vitest**: Unit testing framework
- **Playwright**: E2E testing

## Development Workflow

1. **Component Development**: Build UI components in src/components/
2. **Page Assembly**: Compose pages from components in src/pages/
3. **API Integration**: Use services/ for backend communication
4. **State Management**: Use Redux Toolkit for global state
5. **Testing**: Write unit tests and E2E tests

## API Integration

Backend API runs on http://localhost:8000. Vite proxy configured to forward `/v1/*` requests during development.

## See Also

- [API Documentation](../docs/06-delivery/api/openapi-spec.yaml)
- [UX Guidelines](../docs/06-delivery/frontend/ux-guidelines.md)
