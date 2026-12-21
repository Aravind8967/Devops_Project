pipeline {
    agent any

    stages {
        stage('Git Checkout Test') {
            steps {
                checkout scm

                sh '''
                    echo "GitHub checkout successful"
                    ls -la
                    ls -la src/
                '''
            }
        }
    }
}