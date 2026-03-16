import { Injectable } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { catchError, map, Observable, throwError } from 'rxjs';

export type UploadVideoResponse =
  | { success: true; message: string }
  | { success: false; message: string };

@Injectable({ providedIn: 'root' })
export class VideoUploadService {
  // Adjust if you have an environment baseUrl (recommended)
  private readonly baseUrl = '';

  constructor(private readonly http: HttpClient) {}

  uploadFootballDrillVideo(params: {
    file: File;
    drillType: string;
    // If your auth already injects a token header, you can remove this and
    // rely on your existing interceptor. This is only for the sample backend.
    userIdHeader?: string;
  }): Observable<UploadVideoResponse> {
    const form = new FormData();
    form.append('video', params.file);
    form.append('drill_type', params.drillType);

    return this.http
      .post<UploadVideoResponse>(`${this.baseUrl}/api/upload-video`, form, {
        headers: params.userIdHeader ? { 'X-User-Id': params.userIdHeader } : {},
      })
      .pipe(
        map((res) => res),
        catchError((err: HttpErrorResponse) => {
          const message =
            (err.error && typeof err.error === 'object' && 'message' in err.error && (err.error as any).message) ||
            err.message ||
            'Upload failed';
          return throwError(() => new Error(String(message)));
        })
      );
  }
}

