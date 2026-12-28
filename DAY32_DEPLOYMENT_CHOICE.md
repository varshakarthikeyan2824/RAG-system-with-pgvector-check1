# Deployment Choice Memo: Managed Containers vs Kubernetes

**Project:** Water Utility Knowledge Assistant  
**Day:** 32

## 1. When a managed container service is enough

A managed container service such as Azure Container Apps is suitable when:

- The application has a small number of containerized services.
- We need simple deployment without managing Kubernetes clusters.
- Built-in scaling, health checks and monitoring meet our requirements.
- The team wants to reduce infrastructure management.

**Benefits:** Simpler deployment, lower operational effort and managed infrastructure.

## 2. When Kubernetes is worth it

Kubernetes is suitable when:

- We need control over container deployment and orchestration.
- The application has multiple interconnected services.
- We require configurable health probes and resource limits.
- We need controlled image rollouts and rollback.
- We need greater flexibility over networking and workload configuration.

**Benefits:** Greater control, flexibility, orchestration and deployment management.

## 3. Comparison

| Area | Managed containers | Kubernetes |
|---|---|---|
| Infrastructure management | Mostly managed | Cluster management required |
| Deployment | Simpler | More configurable |
| Scaling | Built-in options | Highly configurable |
| Health checks | Managed configuration | Customizable probes |
| Resource control | Service-dependent | Requests and limits |
| Rollback | Platform-dependent | Deployment rollout undo |

## 4. Decision for this project

For the Day 32 exercise, we used a local Kubernetes cluster because the objective was to understand container orchestration, configure readiness and liveness probes, manage resources and credentials, deploy a new image, and demonstrate rollback.

The assistant was successfully deployed using Kind. The new image rollout and rollback were verified.

**Final decision:** Kubernetes was used for this exercise to demonstrate deployment control and orchestration capabilities. Azure Container Apps deployment was excluded based on the mentor's instruction to work only with Kubernetes.
