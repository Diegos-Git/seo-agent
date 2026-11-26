---
title: "Preview Environments for Pull Requests: A Setup Guide"
slug: "preview-environments-for-pull-requests"
description: "Set up preview environments for pull requests so reviewers can click a link and test every change before it merges."
keyword: "preview environments for pull requests"
secondary_keywords: ["pr preview deployments", "ephemeral environments"]
tags: ["devops", "github", "ci"]
author: "Sam Rivera"
date: "2026-11-20"
status: "review"
---

Preview environments for pull requests give every PR its own temporary copy of your app, with a URL reviewers can open. Instead of pulling a branch and running it locally, a reviewer clicks a link and tests the change. This guide covers how they work and how to set one up with Acme Deploy. (This is a sample article that ships with the example project.)

## How preview environments work

When a pull request opens, your CI builds the branch and deploys it to an isolated environment. The deploy URL is posted back to the PR as a comment or status check. When the PR closes, the environment is deleted.

1. A PR is opened or updated.
2. CI builds the branch.
3. The build is deployed to a unique URL.
4. The URL is posted to the PR.
5. The environment is removed when the PR merges or closes.

## Setting it up

Add a deploy step to your workflow that runs on `pull_request` events. See the [deployment docs](/docs/deploy) for the full configuration reference.

```yaml
on: pull_request
jobs:
  preview:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: acme deploy --preview
```

## What to watch out for

Preview environments share some risks with production. Use separate credentials, seed test data instead of copying production data, and set an expiry so forgotten environments don't keep running. GitHub's documentation on [environments](https://docs.github.com/en/actions/deployment/targeting-different-environments) explains how to scope secrets per environment.

[TODO: confirm how long Acme Deploy keeps preview environments after a PR closes]
