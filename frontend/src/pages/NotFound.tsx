import { Link } from 'react-router-dom'
import { EmptyState } from '../components/ui'

export default function NotFound() {
  return (
    <div className="page">
      <EmptyState
        icon="bi-signpost"
        title="This page doesn’t exist"
        body="The link may be old, or the answer was deleted."
        action={<Link to="/" className="btn btn-dark">Back to home</Link>}
      />
    </div>
  )
}
