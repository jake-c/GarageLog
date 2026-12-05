# GarageLog

GarageLog is a cloud-based vehicle maintenance tracking application that helps users organize their vehicles and maintenance history in one place.

The application allows users to manage multiple vehicles, record completed services, and keep track of upcoming maintenance over time.

---

## Features

- User authentication
- Manage multiple vehicles
- Track maintenance history
- Search and filter service records
- View upcoming maintenance
- Responsive web interface

---

## Tech Stack

### Frontend
- React
- Vite

### Backend
- Python
- AWS Lambda
- API Gateway

### Database
- MongoDB

### Infrastructure
- Terraform
- AWS
- Amazon S3
- Amazon CloudFront
- Amazon EC2

---

## Architecture

```
Browser
   │
   ├── Static Assets
   ▼
CloudFront
   ▼
S3

Browser
   │
   └── API Requests
       ▼
API Gateway
       ▼
AWS Lambda
       ▼
MongoDB
```

---

## Goals

- Practice building a modern cloud-native application
- Explore serverless backend architecture
- Provision infrastructure using Infrastructure as Code
- Develop a production-style full-stack workflow

---

## Getting Started

Instructions for local development and deployment will be added as the project evolves.

## Runnable demo

See [the demo setup](demo/README.md) for a React garage with local accounts, maintenance, problem tracking, and reminders. The existing Lambda and Terraform code is unchanged.
