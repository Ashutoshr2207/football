import { Component, Input, OnInit } from '@angular/core';
import { ResultsService, AthleteResult } from '../../services/results.service';

@Component({
  selector: 'app-results-page',
  templateUrl: './results.component.html',
  styleUrls: ['./results.component.css'],
})
export class ResultsComponent implements OnInit {
  @Input() userId = '';

  loading = false;
  errorMessage = '';
  results: AthleteResult[] = [];

  constructor(private readonly resultsService: ResultsService) {}

  ngOnInit(): void {
    this.load();
  }

  reload(): void {
    this.load();
  }

  private load(): void {
    this.errorMessage = '';

    if (!this.userId.trim()) {
      this.errorMessage = 'Missing user id.';
      return;
    }

    this.loading = true;
    this.resultsService
      .getLatestResults({
        userId: this.userId.trim(),
        limit: 10,
        // Remove this if your auth interceptor already sets headers/tokens.
        userIdHeader: this.userId.trim(),
      })
      .subscribe({
        next: (data) => {
          this.results = Array.isArray(data) ? data : [];
          this.loading = false;
        },
        error: (err: unknown) => {
          this.errorMessage = err instanceof Error ? err.message : 'Failed to load results';
          this.loading = false;
        },
      });
  }
}

