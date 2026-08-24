import { Route, Routes } from 'react-router-dom';
import { AppShell } from './AppShell';
import { DashboardPage } from '../features/dashboard/DashboardPage';
import { LearnPage } from '../features/learn/LearnPage';
import { ReviewPage } from '../features/review/ReviewPage';
import { BacklogPage } from '../features/backlog/BacklogPage';
import { PilePage } from '../features/piles/PilePage';
import { WordDetailPage } from '../features/words/WordDetailPage';
import { PracticePage } from '../features/practice/PracticePage';
import { EmptyState } from '../components/states';

export function App() {
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/piles/:pile" element={<PilePage />} />
        <Route path="/words/:slug" element={<WordDetailPage />} />
        <Route path="/learn" element={<LearnPage />} />
        <Route path="/review" element={<ReviewPage />} />
        <Route path="/backlog" element={<BacklogPage />} />
        <Route path="/practice" element={<PracticePage />} />
        <Route
          path="*"
          element={<EmptyState title="Page not found" description="That page does not exist." />}
        />
      </Routes>
    </AppShell>
  );
}
