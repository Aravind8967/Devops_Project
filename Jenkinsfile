pipeline {
    agent any

    environment {
        AWS_REGION = 'ap-south-1'
    }

    stages {
        
        stage('read env') {

            steps {
                sh "echo aws_account_id = ${env.AWS_ACCOUNT_ID}"
            }
        }

        stage('Git Checkout') {
            steps {
                checkout scm

                sh '''
                    echo "GitHub checkout successful"
                    ls -la
                    ls -la src/
                '''
            }
        }

        stage('AWS Connection Test') {
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'aws-credentials',
                        usernameVariable: 'AWS_ACCESS_KEY_ID',
                        passwordVariable: 'AWS_SECRET_ACCESS_KEY'
                    )
                ]) {
                    sh '''
                        echo "Checking AWS connection"
                        aws sts get-caller-identity --region "$AWS_REGION"
                    '''
                }
            }
        }

        stage('Docker version') {
            steps {
                sh '''
                    whoami
                    id
                    ls -l /var/run/docker.sock
                    docker --version
                    docker info
                    docker ps
                    docker images
                '''
            }
        }
    }
}