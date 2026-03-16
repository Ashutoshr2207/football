import { Component } from '@angular/core';
import { VideoUploadService } from '../../services/video-upload.service';

@Component({
  selector: 'app-video-upload',
  templateUrl: './video-upload.component.html',
  styleUrls: ['./video-upload.component.css'],
})
export class VideoUploadComponent {
  drillType = '';
  selectedFile: File | null = null;

  isUploading = false;
  errorMessage = '';
  successMessage = '';

  constructor(private readonly videoUpload: VideoUploadService) {}

  onFileChange(event: Event) {
    this.errorMessage = '';
    this.successMessage = '';

    const input = event.target as HTMLInputElement;
    const file = input.files && input.files[0] ? input.files[0] : null;
    this.selectedFile = file;
  }

  upload() {
    this.errorMessage = '';
    this.successMessage = '';

    if (!this.selectedFile) {
      this.errorMessage = 'Please select a video file.';
      return;
    }
    if (!this.drillType.trim()) {
      this.errorMessage = 'Please enter a drill type.';
      return;
    }

    // Optional client-side validation (adjust allowed types as needed)
    if (!this.selectedFile.type.startsWith('video/')) {
      this.errorMessage = 'Please select a valid video file.';
      return;
    }

    this.isUploading = true;
    this.videoUpload
      .uploadFootballDrillVideo({
        file: this.selectedFile,
        drillType: this.drillType.trim(),
        // Remove this if your backend gets user_id from auth token.
        userIdHeader: 'REPLACE_WITH_CURRENT_USER_ID',
      })
      .subscribe({
        next: (res) => {
          if (res.success) {
            this.successMessage = res.message;
            this.selectedFile = null;
            this.drillType = '';
          } else {
            this.errorMessage = res.message;
          }
          this.isUploading = false;
        },
        error: (err: unknown) => {
          this.errorMessage = err instanceof Error ? err.message : 'Upload failed';
          this.isUploading = false;
        },
      });
  }
}

