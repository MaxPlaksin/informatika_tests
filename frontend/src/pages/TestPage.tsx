import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation } from '@tanstack/react-query'
import { apiClient, TestVariantPublic, TestResult } from '../api/client'
import './TestPage.css'

export default function TestPage() {
  const { shareLink } = useParams<{ shareLink: string }>()
  const [studentName, setStudentName] = useState('')
  const [answers, setAnswers] = useState<Record<number, string>>({})
  const [showResults, setShowResults] = useState(false)

  const { data: test, isLoading } = useQuery({
    queryKey: ['test', shareLink],
    queryFn: async () => {
      const response = await apiClient.get(`/test-variants/share/${shareLink}`)
      return response.data as TestVariantPublic
    },
    enabled: !!shareLink,
  })

  const submitMutation = useMutation({
    mutationFn: async () => {
      const response = await apiClient.post(`/test-attempts/submit/${shareLink}`, {
        student_name: studentName || undefined,
        answers: Object.entries(answers).map(([task_id, student_answer]) => ({
          task_id: parseInt(task_id),
          student_answer,
        })),
      })
      return response.data as TestResult
    },
    onSuccess: () => {
      setShowResults(true)
    },
  })

  const handleAnswerChange = (taskId: number, value: string) => {
    setAnswers(prev => ({ ...prev, [taskId]: value }))
  }

  const handleSubmit = () => {
    if (Object.keys(answers).length === 0) {
      alert('Пожалуйста, ответьте хотя бы на один вопрос')
      return
    }
    submitMutation.mutate()
  }

  if (isLoading) {
    return <div className="test-page loading">Загрузка теста...</div>
  }

  if (!test) {
    return (
      <div className="test-page error">
        <h2>Тест не найден</h2>
        <p>Проверьте правильность ссылки</p>
      </div>
    )
  }

  if (showResults && submitMutation.data) {
    return <TestResults results={submitMutation.data} />
  }

  return (
    <div className="test-page">
      <div className="container">
        <div className="test-header">
          <h1>{test.name}</h1>
          {test.description && <p className="test-description">{test.description}</p>}
          <div className="test-info">
            <span>Тип: {test.exam_type}</span>
            <span>Задач: {test.tasks.length}</span>
          </div>
        </div>

        <div className="student-name-input">
          <label>Ваше имя (опционально):</label>
          <input
            type="text"
            value={studentName}
            onChange={(e) => setStudentName(e.target.value)}
            placeholder="Введите ваше имя"
          />
        </div>

        <div className="tasks-container">
          {test.tasks.map((task, index) => (
            <div key={task.id} className="task-item">
              <div className="task-number-badge">Задача {index + 1}</div>
              <div className="task-content">
                <div dangerouslySetInnerHTML={{ __html: task.content }} />
                {task.image_url && (
                  <img
                    src={`http://localhost:8000${task.image_url}`}
                    alt={`Задача ${index + 1}`}
                    className="task-image"
                  />
                )}
                {task.attachments && task.attachments.length > 0 && (
                  <div className="task-attachments">
                    <strong>Файлы к заданию:</strong>
                    <ul>
                      {task.attachments
                        .slice()
                        .sort((a, b) => a.order - b.order)
                        .map((attachment) => (
                          <li key={attachment.id}>
                            <a
                              href={`http://localhost:8000${attachment.file_path}`}
                              target="_blank"
                              rel="noopener noreferrer"
                            >
                              {attachment.description || attachment.file_path}
                            </a>
                            {' '}
                            <span>({attachment.file_type})</span>
                          </li>
                        ))}
                    </ul>
                  </div>
                )}
              </div>
              <div className="answer-input">
                <label>Ваш ответ:</label>
                <input
                  type="text"
                  value={answers[task.id] || ''}
                  onChange={(e) => handleAnswerChange(task.id, e.target.value)}
                  placeholder="Введите ответ"
                />
              </div>
            </div>
          ))}
        </div>

        <div className="submit-section">
          <button
            className="submit-button"
            onClick={handleSubmit}
            disabled={submitMutation.isPending}
          >
            {submitMutation.isPending ? 'Проверка...' : 'Проверить'}
          </button>
          <p className="submit-hint">
            После нажатия кнопки "Проверить" тест будет завершен и вы увидите результаты
          </p>
        </div>
      </div>
    </div>
  )
}

function TestResults({ results }: { results: TestResult }) {
  const navigate = useNavigate()

  return (
    <div className="test-results">
      <div className="container">
        <div className="results-header">
          <h1>Результаты теста</h1>
          <div className="score-summary">
            <div className="score-circle">
              <div className="score-value">{results.total_score}</div>
              <div className="score-max">из {results.max_score}</div>
            </div>
            <div className="score-percentage">
              {Math.round((results.total_score / results.max_score) * 100)}%
            </div>
          </div>
        </div>

        <table className="results-table">
          <thead>
            <tr>
              <th>№</th>
              <th>Задача</th>
              <th>Ваш ответ</th>
              <th>Правильный ответ</th>
              <th>Результат</th>
            </tr>
          </thead>
          <tbody>
            {results.answers.map((answer, index) => (
              <tr
                key={answer.task_id}
                className={answer.is_correct ? 'correct' : 'incorrect'}
              >
                <td>{index + 1}</td>
                <td>
                  <div className="task-preview">
                    {answer.task_image_url && (
                      <img
                        src={`http://localhost:8000${answer.task_image_url}`}
                        alt={`Задача ${index + 1}`}
                        className="task-preview-image"
                      />
                    )}
                    <div
                      className="task-content-preview"
                      dangerouslySetInnerHTML={{ __html: answer.task_content }}
                    />
                  </div>
                </td>
                <td className="answer-cell">
                  {answer.student_answer || <span className="empty-answer">—</span>}
                </td>
                <td className="answer-cell">{answer.correct_answer}</td>
                <td className="result-cell">
                  {answer.is_correct ? (
                    <span className="result-correct">✓ Правильно</span>
                  ) : (
                    <span className="result-incorrect">✗ Неправильно</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        <div className="results-actions">
          <button onClick={() => navigate('/')}>Вернуться на главную</button>
        </div>
      </div>
    </div>
  )
}

