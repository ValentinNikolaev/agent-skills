---
name: admin-dashboard-design
description: Design, build, or redesign admin and back-office dashboards, including operational queues and analytical overviews. Use for application screens that help operators triage records or staff interpret metrics. Excludes Grafana configuration, generic landing pages, and read-only review of completed diffs.
---

# Admin dashboard design

Start with who opens the screen, what they need to decide, and where that decision leads. Inspect existing routes, components, tokens, supported viewports, data contracts and permissions. Use the existing application shell and design system. For each proposed block, name the question it answers, the data it needs, and the next step it supports. Remove blocks that duplicate an answer. Keep this brief proportional to the change.

Read [screen patterns](references/screen-patterns.md) for the applicable workflow. Use [design evidence](references/design-evidence.md) when you need the provenance or tradeoffs behind a choice.

## Set the hierarchy before building

- For an operational queue, give records and their next actions the most space. Order the default view by the operator's priorities. Put a small summary above it only when that summary changes what the operator does or opens a matching filtered queue.
- For an analytical overview, give the main comparison or trend visual priority. Show the metric definition and scope where they matter to its interpretation, then offer a breakdown that helps explain the change.
- When both jobs belong on one screen, identify the primary job for this audience. Keep the secondary job subordinate or reachable through a clear navigation choice. Use proximity, alignment, spacing, and typography to establish priority. Reserve strong color for states and series that need distinction.

## Choose displays the data can support

- Use a number for magnitude, a table for identifiable records and exact comparisons, bars for comparing categories, and a time-series view when change over time matters. Use a shared time range and bucket alignment for related trends. Separate incompatible scales or series that would hide smaller changes. Use stacked areas or bars when the components form a meaningful total.
- Name units and meaningful precision. Keep colors stable across views and use text, markers, or labels to convey meaning independently of color. Give legends and labels enough room at the supported widths.
- Label the data scope and time basis where a reader could misread them. Use the canonical source or definition for each metric. For rates, preserve the numerator and denominator through filters and aggregation. Distinguish zero, missing, delayed, partial, suppressed, and failed data wherever those states occur. Mark incomplete periods or exclude them from comparisons when their coverage differs.
- Carry the relevant filters, time scope, and selection into detail views and back. Use an existing supported destination. For a design-only brief, describe required data, routes, or permissions as dependencies when they are missing.

## Verify the result

For implemented screens, use realistic data and open the rendered dashboard at representative wide and narrow widths supported by the project. Follow the main task from the first view through its meaningful endpoint. Check keyboard access, recognizable focus, label legibility, overflow, and an applicable adverse state. Look for failure modes such as two panels silently using different scopes, a visually hidden urgent row, or a detail view that resets context. Record the path and the outcome you observed. For design-only requests, specify the same acceptance path and its expected result. Identify anything that could not be exercised.
