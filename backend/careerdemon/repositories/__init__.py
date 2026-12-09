"""Persistence repositories for CareerDaemon."""

from careerdemon.repositories.applications import ApplicationRepository
from careerdemon.repositories.candidates import CandidateRepository
from careerdemon.repositories.jobs import JobPostingRepository

__all__ = ["ApplicationRepository", "CandidateRepository", "JobPostingRepository"]
