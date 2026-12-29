import { Link } from 'react-router'
import { LuArrowRight } from 'react-icons/lu'
import SupportLinks from '../atlas/SupportLinks'
import ridge from '../atlas/art/ridge.png'

export default function Donate() {
  return <article className="project-story project-support">
    <div className="project-spread">
      <div>
        <h1>Keep the atlas free.</h1>
        <p>Mapping Sasquatch is an independent project. Contributions help cover map services, hosting and the work of bringing more collections online.</p>
        <SupportLinks/>
        <small>Donations are optional. Everyone has the same access to the archive.</small>
      </div>
      <img src={ridge} alt="Illustration of a trail along a golden mountain ridge"/>
    </div>
    <section className="project-essay">
      <h2>Other ways to help</h2>
      <div>
        <p>Found a misplaced pin or a date that conflicts with an account? Open an issue on GitHub with the collection name, report number or page, and a link to the published source. Leave out private addresses and witness contact details.</p>
        <p>Developers can help improve the map, contribute a new importer or test the interface on a phone.</p>
        <Link to="/sources" className="ar-link">Explore the source records <LuArrowRight/></Link>
      </div>
    </section>
  </article>
}
