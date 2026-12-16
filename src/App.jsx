import { Navigate, Route, Routes } from 'react-router-dom'
import { useEffect } from 'react'
import { testConnection } from './lib/testConnection'
import { StudioProvider } from './context/StudioContext'
import Navbar from './components/Navbar'
import UnlockModal from './components/UnlockModal'
import FeedbackModal from './components/FeedbackModal'
import OnboardingTutorial from './components/OnboardingTutorial'
import HomePage from './pages/HomePage'
import LoginPage from './pages/LoginPage'
import RegisterPage from './pages/RegisterPage'
import CreateStudioPage from './pages/CreateStudioPage'
import ApprovalPage from './pages/ApprovalPage'
import ProjectStoryPage from './pages/ProjectStoryPage'
import CharacterReviewPage from './pages/CharacterReviewPage'
import ScriptReviewPage from './pages/ScriptReviewPage'
import GenerationStatusPage from './pages/GenerationStatusPage'
import ProjectMediaLibraryPage from './pages/ProjectMediaLibraryPage'
import VideoPlayerPage from './pages/VideoPlayerPage'
import MyCollectionPage from './pages/MyCollectionPage'
import PlansPage from './pages/PlansPage'
import BillingHistoryPage from './pages/BillingHistoryPage'
import PaymentMethodsPage from './pages/PaymentMethodsPage'
import LinkCardPage from './pages/LinkCardPage'
import AccountSettingsPage from './pages/AccountSettingsPage'

export default function App() {
  useEffect(() => {
    testConnection()
  }, [])

  return (
    <StudioProvider>
      <div className="min-h-screen bg-studio-bg text-studio-text flex flex-col">
        <Navbar />
        <main className="flex-1">
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/create" element={<Navigate to="/create/text-to-video" replace />} />
            <Route path="/create/approval" element={<ApprovalPage />} />
            <Route path="/create/status" element={<GenerationStatusPage />} />
            <Route path="/create/status/:id" element={<GenerationStatusPage />} />
            <Route path="/create/:mode" element={<CreateStudioPage />} />
            <Route path="/projects/:projectId/story" element={<ProjectStoryPage />} />
            <Route path="/projects/:projectId/characters" element={<CharacterReviewPage />} />
            <Route path="/projects/:projectId/script" element={<ScriptReviewPage />} />
            <Route path="/projects/:projectId/progress" element={<GenerationStatusPage />} />
            <Route path="/projects/:projectId/media" element={<ProjectMediaLibraryPage />} />
            <Route path="/collection" element={<MyCollectionPage />} />
            <Route path="/player/:id" element={<VideoPlayerPage />} />
            <Route path="/plans" element={<PlansPage />} />
            <Route path="/billing/history" element={<BillingHistoryPage />} />
            <Route path="/billing/payment-methods" element={<PaymentMethodsPage />} />
            <Route path="/billing/link-card" element={<LinkCardPage />} />
            <Route path="/settings" element={<AccountSettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
        <UnlockModal />
        <FeedbackModal />
        <OnboardingTutorial />
      </div>
    </StudioProvider>
  )
}
