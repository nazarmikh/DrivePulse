import { Capabilities } from '@/components/home/capabilities'
import { DemoEnvironment, DocsCta } from '@/components/home/demo-environment'
import { Hero } from '@/components/home/hero'
import { Workflow } from '@/components/home/workflow'
import { SiteFooter } from '@/components/site/site-footer'
import { SiteHeader } from '@/components/site/site-header'

export default function HomePage() {
  return (
    <>
      <SiteHeader />
      <main>
        <Hero />
        <Capabilities />
        <Workflow />
        <DemoEnvironment />
        <DocsCta />
      </main>
      <SiteFooter />
    </>
  )
}
