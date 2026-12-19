# Kotodama

I built Kotodama to take different kinds of web apps from idea to production using a common deployment process. A small experiment, an internal tool and an app a business relies on can all start from the same platform. Each can have its own design, workflows and data.

## What it can do

- **Build on a reusable foundation.** A business app can start from a template and use shared services such as sign-in. Kotodama calls these apps **Vessels**. Each has its own interface, configuration and data so it can be adapted to a particular organisation.
- **Host an independent app.** A small web app can keep its own Git repository and run at its own address. Kotodama calls these apps **Familiars**. This option works for games, prototypes and tools whose data can stay in the browser.
- **Manage apps through their lifecycle.** The **Scrying Pool** is the private dashboard for configuring and managing deployments. Changes can be reviewed and tested on a staging branch before release. Business apps have backup and restore, and hosted apps are limited in what they can access.

These choices help me give each project the infrastructure it needs. A tool for a school, a scheduling app for a studio or a browser game may have very different requirements. Reusing the deployment process and shared services makes it easier to maintain those apps as the platform grows.

## How it came to life

Kotodama grew out of a practical question: how much of the work behind one app could carry over to the next? I started with a shared engine and business templates. Real projects showed me where configuration, deployment and recovery needed to be more repeatable. I added a simpler hosting option as I began experimenting with smaller apps.

## What reuse looks like

**Big Yes** was the original theatre project, built for a different client. It became the starting template for **ImprovazApp** (formerly Improvazilla), which a theatre in Tokyo now uses in production. ImprovazApp has its own look, configuration and data. For features such as the inbox, both apps call the same API in Kotodama. The engine checks who is signed in and uses the data for that theatre. Each app can evolve its own interface while the shared feature is maintained in one place.

The same platform also hosts **Caelorum**, a small tarot-reading app I built to experiment and learn. **Job Hunt** is being prepared as a hosted demo with fictional records and a separate edition people will be able to run on their own computers.

What keeps me building Kotodama is the freedom to follow an idea into a new setting. A small experiment can teach me something I bring to the next project. A recurring business need can become a capability I can reuse. I want that freedom to come with a dependable way to ship, secure and maintain what I build.
