import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
})

export interface TaskAttachment {
  id: number
  file_path: string
  file_type: string
  description?: string
  order: number
}

export interface TaskAnswerOption {
  id: number
  text: string
  is_correct: boolean
  order: number
}

export interface Task {
  id: number
  topic: string
  task_number: number
  exam_type: string
  content: string
  image_url?: string
  correct_answer: string
  attachments?: TaskAttachment[]
  answer_options?: TaskAnswerOption[]
}

export interface TestVariant {
  id: number
  name: string
  description?: string
  exam_type: string
  share_link: string
  is_active: boolean
  tasks: Array<{
    id: number
    order: number
    task: Task
  }>
}

export interface TestVariantPublic {
  id: number
  name: string
  description?: string
  exam_type: string
  tasks: Array<{
    id: number
    topic: string
    task_number: number
    content: string
    image_url?: string
    attachments?: TaskAttachment[]
  }>
}

export interface TestResult {
  attempt_id: number
  total_score: number
  max_score: number
  answers: Array<{
    task_id: number
    task_content: string
    task_image_url?: string
    student_answer?: string
    correct_answer: string
    is_correct: boolean
  }>
}

export interface TestAttempt {
  id: number
  test_variant_id: number
  test_variant_name: string
  student_name?: string
  started_at: string
  completed_at?: string
  is_completed: boolean
  total_score: number
  max_score: number
}

